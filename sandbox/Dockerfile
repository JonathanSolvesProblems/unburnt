# The sandbox Unburnt opens documents in. Built on the OpenShell community base image, then
# exported as a root filesystem tar for OpenShell's VM driver (no Docker needed at run time).
FROM ghcr.io/nvidia/openshell-community/sandboxes/base:latest

USER root
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      libreoffice-writer-nogui libreoffice-calc-nogui libreoffice-impress-nogui \
      libimage-exiftool-perl mat2 poppler-utils qpdf ghostscript zbar-tools \
      fonts-dejavu-core file unzip python3-venv \
    && rm -rf /var/lib/apt/lists/*

# Python tools for the dots decoder and document inspection, in a venv every user can read.
# Built on the system Python in /usr: the base image's own Python lives under /sandbox, which
# OpenClaw replaces with the synced workspace, so a venv built on it loses its interpreter.
RUN /usr/bin/python3 -m venv /opt/unburnt && /opt/unburnt/bin/pip install --no-cache-dir \
      deda==2.0b4 opencv-python-headless pymupdf pypdf python-docx openpyxl pillow \
    && /opt/unburnt/bin/pip uninstall -y opencv-python \
    && /opt/unburnt/bin/pip install --no-cache-dir --force-reinstall --no-deps opencv-python-headless \
    && /opt/unburnt/bin/deda_parse_print --help >/dev/null
ENV PATH="/opt/unburnt/bin:${PATH}"

# The inspector and cleaner the agent runs. A rootfs export drops ENV, so the command is a
# script on the default PATH that names the venv's interpreter itself.
COPY unburnt /opt/unburnt/src/unburnt
RUN printf '#!/bin/sh\nPYTHONPATH=/opt/unburnt/src exec /opt/unburnt/bin/python3 -m unburnt "$@"\n' > /usr/local/bin/unburnt \
    && chmod 755 /usr/local/bin/unburnt \
    && printf '#!/bin/sh\nexec /opt/unburnt/bin/deda_parse_print "$@"\n' > /usr/local/bin/deda_parse_print \
    && chmod 755 /usr/local/bin/deda_parse_print \
    && unburnt --help >/dev/null

USER sandbox
