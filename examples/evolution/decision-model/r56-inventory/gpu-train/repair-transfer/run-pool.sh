#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c pool.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-repair-pool01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$base/r56-repair-frozen01/state")" = REPAIR_FROZEN_TERMINAL_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo CAPTURE_USER_POOL | tee "$out/state"
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
timeout --signal=TERM --kill-after=20s 180s "$python" -B pool-capture.py inventory "$out/features" >"$out/capture.log" 2>&1
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo FIT_CPU_POOL | tee "$out/state"
mkdir "$out/results"
CUDA_VISIBLE_DEVICES='' timeout --signal=TERM --kill-after=10s 90s "$python" -B cardinality.py "$out/features" "$out/results" pool
echo REPAIR_POOL_TERMINAL_NO_PROMOTION | tee "$out/state"
