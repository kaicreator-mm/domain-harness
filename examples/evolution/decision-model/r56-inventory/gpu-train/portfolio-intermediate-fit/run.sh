#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c intermediate.sha256
out="$HOME/.cache/domain-harness/v01110/r56-portfolio-intermediate-fit01"
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc)); then echo "HOLD_EXIT_$rc" > "$out/state"; fi' EXIT
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
echo PORTFOLIO_INTERMEDIATE_FIT_RUNNING > "$out/state"
timeout --signal=TERM --kill-after=20s 660s "$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python" -B experiment.py "$out"
echo PORTFOLIO_INTERMEDIATE_FIT_TERMINAL > "$out/state"
