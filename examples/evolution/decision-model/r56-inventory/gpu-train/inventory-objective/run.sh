#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c objective.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-inventory-objective02"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$base/r56-grouped-adaptation01/state")" = GROUPED_ADAPT_TERMINAL_NO_PROMOTION
test "$(cat "$base/r56-inventory-objective01/state")" = HOLD_EXIT_1_NO_RETRY
test ! -e "$base/r56-inventory-objective01/control-nll/receipt.json"
test ! -e "$base/r56-inventory-objective01/fit-nll"
test -d "$out"
test -f "$out/initial.safetensors"
test -f "$out/split.json"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
for objective in nll mse; do
 test -f "$out/control-$objective/receipt.json"
done
for mode in fit eval; do
 for objective in nll mse; do
  echo "WAIT_${mode}_$objective" | tee "$out/state"
  deadline=$((SECONDS+600))
  while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
   test "$SECONDS" -lt "$deadline"
   sleep 5
  done
  mkdir "$out/$mode-$objective"
  echo "${mode}_$objective" | tee "$out/state"
  timeout --signal=TERM --kill-after=20s 300s "$python" -B experiment.py "$mode" "$objective" "$out/$mode-$objective"
  test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
 done
done
echo INVENTORY_OBJECTIVE_TERMINAL_NO_PROMOTION | tee "$out/state"
