#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c grouped.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-grouped-adaptation01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$base/r56-repair-midlayer-readout01/state")" = REPAIR_READOUT_TERMINAL_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo CONTROL_CPU | tee "$out/state"
mkdir "$out/control"
CUDA_VISIBLE_DEVICES='' timeout 90s "$python" -B experiment.py control "$out/control"
for arm in fit eval; do
 echo "WAIT_$arm" | tee "$out/state"
 deadline=$((SECONDS+1200))
 while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
  test "$SECONDS" -lt "$deadline"
  sleep 5
 done
 mkdir "$out/$arm"
 echo "$arm" | tee "$out/state"
 if [[ "$arm" = fit ]]; then cap=300; else cap=180; fi
 timeout --signal=TERM --kill-after=20s "${cap}s" "$python" -B experiment.py "$arm" "$out/$arm"
 test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
done
echo REFIT_CPU | tee "$out/state"
CUDA_VISIBLE_DEVICES='' timeout 90s "$python" -B refit.py "$out"
echo GROUPED_ADAPT_TERMINAL_NO_PROMOTION | tee "$out/state"
