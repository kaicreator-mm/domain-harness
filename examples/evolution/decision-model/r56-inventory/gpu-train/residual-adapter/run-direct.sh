#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c direct.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-repair-residual-direct01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$base/r56-repair-residual01/state")" = RESIDUAL_TERMINAL_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo WAIT_GPU_IDLE | tee "$out/state"
deadline=$((SECONDS+1200))
while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
 test "$SECONDS" -lt "$deadline"
 sleep 5
done
echo FIT_DIRECT_RANK4 | tee "$out/state"
timeout --signal=TERM --kill-after=20s 480s "$python" -B fit-direct.py direct-rank4 300 "$PWD/../repair-transfer/train.jsonl" "$out/fit" >"$out/fit.log" 2>&1
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo EVAL_DIRECT_RANK4 | tee "$out/state"
timeout --signal=TERM --kill-after=20s 180s "$python" -B evaluate-direct.py "$out/fit" direct-rank4 "$out/dev.json" >"$out/eval.log" 2>&1
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo DIRECT_RESIDUAL_TERMINAL_NO_PROMOTION | tee "$out/state"
