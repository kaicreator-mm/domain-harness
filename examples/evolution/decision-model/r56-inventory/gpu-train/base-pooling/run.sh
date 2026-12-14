#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c base.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-base-pooling01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
for domain in repair inventory; do
 echo "WAIT_${domain}" | tee "$out/state"
 deadline=$((SECONDS+1200))
 while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
  test "$SECONDS" -lt "$deadline"
  sleep 5
 done
 mkdir "$out/$domain"
 echo "CAPTURE_${domain}" | tee "$out/state"
 timeout --signal=TERM --kill-after=20s 300s "$python" -B "capture-$domain.py" base "$out/$domain/features"
 test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
 echo "FIT_${domain}_CPU" | tee "$out/state"
 mkdir "$out/$domain/results"
 CUDA_VISIBLE_DEVICES='' timeout --signal=TERM --kill-after=10s 90s "$python" -B fit.py "$domain" "$out/$domain/features" "$out/$domain/results"
done
echo BASE_POOL_TERMINAL_NO_PROMOTION | tee "$out/state"
