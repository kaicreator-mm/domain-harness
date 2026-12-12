#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c probe.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-prefix-cache-training01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test "$(cat "$base/r56-fieldwise-chat01/state")" = FIELDWISE_CHAT_TERMINAL_NO_PROMOTION
test "$(cat "$base/r56-batch-train-throughput02/state")" = TRAIN_THROUGHPUT_TERMINAL_NO_PROMOTION
echo "0b70d693712221940b6cd49e613623eebf72532eec211e77d7d733c10bdf6d74  $base/r56-batch-train-throughput02/summary.json" | sha256sum -c -
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo WAIT_GPU_IDLE | tee "$out/state"
deadline=$((SECONDS+600))
while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
 test "$SECONDS" -lt "$deadline";sleep 5
done
echo PREFIX_CACHE_TRAINING | tee "$out/state"
timeout --signal=TERM --kill-after=30s 1200s "$python" -B probe.py "$out"
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo PREFIX_CACHE_TERMINAL_NO_PROMOTION | tee "$out/state"
