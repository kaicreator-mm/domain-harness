#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c evaluate.sha256
base="$HOME/.cache/domain-harness/v01110"
asset="$base/r56-inventory-objective02"
out="$base/r56-inventory-objective-eval01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$asset/state")" = HOLD_EXIT_1_NO_RETRY
test ! -e "$asset/eval-nll/summary.json"
test ! -e "$asset/eval-mse"
echo '3af8333df41ebaabdec12c12a1a6bb9451014c101287cf8ccc4ca388471d545c  '"$asset/fit-nll/adapter.safetensors" | sha256sum -c -
echo 'ec7e1de3ed09255dcf7e706037017a0f0ec43dca86c0cda8d4042577b21e359d  '"$asset/fit-mse/adapter.safetensors" | sha256sum -c -
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
for objective in nll mse; do
 echo "WAIT_$objective" | tee "$out/state"
 deadline=$((SECONDS+600))
 while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
  test "$SECONDS" -lt "$deadline"
  sleep 5
 done
 mkdir "$out/eval-$objective"
 echo "EVAL_$objective" | tee "$out/state"
 timeout --signal=TERM --kill-after=20s 180s "$python" -B evaluate-corrected.py eval "$objective" "$out/eval-$objective"
 test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
done
echo INVENTORY_OBJECTIVE_EVAL_TERMINAL_NO_PROMOTION | tee "$out/state"
