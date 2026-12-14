#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c runtime.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-depth-runtime01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$base/r56-depth-readout01/state")" = DEPTH_TERMINAL_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo FIT_CPU | tee "$out/state"
mkdir "$out/heads"
CUDA_VISIBLE_DEVICES='' timeout 90s "$python" -B fit.py "$out/heads"
for depth in 34 38 42; do
 echo "WAIT_$depth" | tee "$out/state"
 deadline=$((SECONDS+600))
 while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
  test "$SECONDS" -lt "$deadline"
  sleep 5
 done
 echo "EVAL_$depth" | tee "$out/state"
 timeout --signal=TERM --kill-after=20s 180s "$python" -B probe.py "$depth" "$out/$depth"
 test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
done
echo DEPTH_RUNTIME_TERMINAL_NO_PROMOTION | tee "$out/state"
