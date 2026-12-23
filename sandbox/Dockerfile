# The sandbox Unburnt opens documents in. Built on the OpenShell community base image, then
# exported as a root filesystem tar for OpenShell's VM driver (no Docker needed at run time).
FROM ghcr.io/nvidia/openshell-community/sandboxes/base:latest@sha256:aeef1c63f00e2913ea002ccb3aaf925f338b5c5d70e63576f0d95c16a138044e

USER root
ENV DEBIAN_FRONTEND=noninteractive

# The base image is made for coding agents: OpenCode, Copilot, Codex and Claude Code, npm's cache, a compiler, Git,
# Node. None of it opens a document, a box for hostile files is better off without it, and OpenShell copies the
# whole image in for every new conversation: 1.6 GB without them, 4.6 GB with.
RUN rm -rf /usr/lib/node_modules /root/.npm /root/.cache /root/.local /root/.claude /root/.claude.json \
      /usr/local/bin/claude /usr/local/bin/uv /usr/local/bin/python /usr/local/bin/python3 \
      /sandbox/.uv /sandbox/.venv /sandbox/.claude /sandbox/.agents \
    && find /usr/bin -xtype l -delete \
    && apt-get purge -y -qq --auto-remove nodejs gh git build-essential 'gcc*-x86-64-linux-gnu' 'g++*' 'cpp*' binutils
RUN apt-get update && apt-get install -y --no-install-recommends \
      libreoffice-writer-nogui libreoffice-calc-nogui libreoffice-impress-nogui \
      libimage-exiftool-perl mat2 poppler-utils qpdf ghostscript zbar-tools \
      fonts-dejavu-core file unzip python3-venv \
    && rm -rf /var/lib/apt/lists/*

# Python tools for the dots decoder and document inspection, in a venv every user can read.
# Built on the system Python in /usr: the base image's own Python lives under /sandbox, which
# OpenClaw replaces with the synced workspace, so a venv built on it loses its interpreter.
RUN /usr/bin/python3 -m venv /opt/unburnt && /opt/unburnt/bin/pip install --no-cache-dir --timeout 90 --retries 8 \
      deda==2.0b4 opencv-python-headless pymupdf pypdf python-docx openpyxl pillow pillow-heif idna==3.19 \
    && /opt/unburnt/bin/pip uninstall -y opencv-python \
    && /opt/unburnt/bin/pip install --no-cache-dir --force-reinstall --no-deps opencv-python-headless \
    && /opt/unburnt/bin/deda_parse_print --help >/dev/null
ENV PATH="/opt/unburnt/bin:${PATH}"

# MAT2's library (libmat2, with PyGObject and cairo) comes from apt. Put the system packages
# after the venv's own, so strip mode can call it in-process: the mat2 command starts a process
# pool, whose semaphores live in /dev/shm, and the desk's policy does not make that writable.
RUN echo /usr/lib/python3/dist-packages > "$(/opt/unburnt/bin/python3 -c 'import site; print(site.getsitepackages()[0])')/system-dist.pth" \
    && /opt/unburnt/bin/python3 -c "from libmat2 import parser_factory; import pymupdf, cv2, PIL"

# The reader's own interpreter: a real copy, so OpenShell can tell it from every other Python in the
# box and give the one route in policies/reading.yaml to it alone. No packages: it needs none.
RUN /usr/bin/python3 -m venv --copies --without-pip /opt/unburnt-reader \
    && test "$(readlink -f /opt/unburnt-reader/bin/python3)" = /opt/unburnt-reader/bin/python3 \
    && /opt/unburnt-reader/bin/python3 -I -c "import json, urllib.request, zlib"

# The inspector and cleaner the agent runs. A rootfs export drops ENV, so the command is a
# script on the default PATH that names the venv's interpreter itself.
COPY unburnt /opt/unburnt/src/unburnt
RUN printf '#!/bin/sh\nPYTHONPATH=/opt/unburnt/src exec /opt/unburnt/bin/python3 -m unburnt "$@"\n' > /usr/local/bin/unburnt \
    && chmod 755 /usr/local/bin/unburnt \
    && printf '#!/bin/sh\nexec /opt/unburnt/bin/deda_parse_print "$@"\n' > /usr/local/bin/deda_parse_print \
    && chmod 755 /usr/local/bin/deda_parse_print \
    && unburnt --help >/dev/null

USER sandbox
