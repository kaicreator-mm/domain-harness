#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c overnight.sha256
cd ..
sha256sum -c worker.sha256
cd overnight
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
base="$HOME/.cache/domain-harness/v01110"
exec 9>"$base/r56-inventory-unattended01.lock"
flock -n 9
exec "$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python" -B supervise.py "$base/r56-inventory-unattended01"
