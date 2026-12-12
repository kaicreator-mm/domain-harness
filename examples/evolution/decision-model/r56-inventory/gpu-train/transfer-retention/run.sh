#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c retention.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-repair-retention01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo WAIT_GPU_IDLE | tee "$out/state"
deadline=$((SECONDS+1200))
while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
 test "$SECONDS" -lt "$deadline"
 sleep 5
done
for panel in dev contrast; do
 echo "EVAL_$panel" | tee "$out/state"
 test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
 timeout --signal=TERM --kill-after=20s 180s "$python" -B evaluate.py "$base/r56-repair-transfer01" mlp-factor "$out/$panel.json" "$panel" >"$out/$panel.log" 2>&1
done
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo RETENTION_TERMINAL_NO_PROMOTION | tee "$out/state"
