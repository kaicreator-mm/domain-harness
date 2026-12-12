#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c pooling.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-inventory-pooling01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$base/r56-repair-rank2-01/state")" = RANK2_TERMINAL_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo WAIT_GPU_IDLE | tee "$out/state"
deadline=$((SECONDS+1200))
while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
 test "$SECONDS" -lt "$deadline"
 sleep 5
done
echo CAPTURE_INVENTORY_POOL | tee "$out/state"
timeout --signal=TERM --kill-after=20s 300s "$python" -B capture.py inventory "$out/features"
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo FIT_CPU | tee "$out/state"
mkdir "$out/results"
CUDA_VISIBLE_DEVICES='' timeout --signal=TERM --kill-after=10s 90s "$python" -B fit.py inventory "$out/features" "$out/results"
echo INVENTORY_POOL_TERMINAL_NO_PROMOTION | tee "$out/state"
