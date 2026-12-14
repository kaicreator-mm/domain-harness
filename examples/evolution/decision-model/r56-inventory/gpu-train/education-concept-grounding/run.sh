#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c lora.sha256
out="$HOME/.cache/domain-harness/v01110/r56-education-concept-grounding01"
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc)); then echo "HOLD_EXIT_$rc" > "$out/state"; fi' EXIT
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
echo WAIT_GPU_IDLE > "$out/state"
deadline=$((SECONDS+120))
while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do test "$SECONDS" -lt "$deadline"; sleep 5; done
echo EDUCATION_CONCEPT_GROUNDING_RESEARCH > "$out/state"
timeout --signal=TERM --kill-after=20s 300s "$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python" -B experiment.py "$out"
timeout --signal=TERM --kill-after=20s 120s "$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python" -B experiment.py "$out" reload
echo EDUCATION_CONCEPT_GROUNDING_TERMINAL > "$out/state"
