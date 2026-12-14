#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c shared.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-shared-adapter01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$base/r56-repair-retention01/state")" = RETENTION_TERMINAL_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo BUILD_TRAIN | tee "$out/state"
"$python" -B build.py "$base/r56-inventory-balanced01/train.jsonl" "$out/train.jsonl"
echo WAIT_GPU_IDLE | tee "$out/state"
deadline=$((SECONDS+1200))
while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
 test "$SECONDS" -lt "$deadline"
 sleep 5
done
echo FIT_SHARED | tee "$out/state"
timeout --signal=TERM --kill-after=20s 600s "$python" -B fit.py shared 360 "$out/train.jsonl" "$out/fit" >"$out/fit.log" 2>&1
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo EVAL_SHARED | tee "$out/state"
timeout --signal=TERM --kill-after=20s 240s "$python" -B evaluate.py "$out" >"$out/eval.log" 2>&1
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo SHARED_TERMINAL_NO_PROMOTION | tee "$out/state"
