#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c readout.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-quantized-readout01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$base/r56-inventory-objective-eval01/state")" = INVENTORY_OBJECTIVE_EVAL_TERMINAL_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
for model in minicpm5-2b gemma-4-12b minicpm5-15b-a2.5b; do
 echo "WAIT_$model" | tee "$out/state"
 deadline=$((SECONDS+1200))
 while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
  test "$SECONDS" -lt "$deadline"
  sleep 5
 done
 mkdir "$out/$model"
 echo "CAPTURE_$model" | tee "$out/state"
 timeout --signal=TERM --kill-after=30s 1000s "$python" -B capture.py "$model" "$out/$model"
 test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
 echo "FIT_$model" | tee "$out/state"
 CUDA_VISIBLE_DEVICES='' timeout 90s "$python" -B fit.py "$out/$model"
done
echo QUANTIZED_READOUT_TERMINAL_NO_PROMOTION | tee "$out/state"
