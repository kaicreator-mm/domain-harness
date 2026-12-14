#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c coherent.sha256
(cd ../postfit; sha256sum -c postfit.sha256)
(cd ../contrast; sha256sum -c contrast.sha256)
base="$HOME/.cache/domain-harness/v01110"
prior="$base/r56-inventory-head-retention01"
out="$base/r56-inventory-coherent01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo WAIT_HEAD_RETENTION | tee "$out/state"
deadline=$((SECONDS+14400))
while [[ "$(cat "$prior/state")" != HEAD_RETENTION_TERMINAL_NO_PROMOTION ]]; do
  test "$SECONDS" -lt "$deadline"
  systemctl --user is-active --quiet dh-r56-inventory-head-retention01.service
  sleep 5
done
for i in {1..15}; do
  if ! systemctl --user is-active --quiet dh-r56-inventory-head-retention01.service; then break; fi
  sleep 2
done
! systemctl --user is-active --quiet dh-r56-inventory-head-retention01.service
test "$(systemctl --user show dh-r56-inventory-head-retention01.service -p Result --value)" = success
echo FIT_CPU_COHERENT | tee "$out/state"
CUDA_VISIBLE_DEVICES='' timeout --signal=TERM --kill-after=15s 180s "$python" -B fit.py "$out" >"$out/fit.log" 2>&1
for panel in dev contrast; do
  echo "EVAL_$panel" | tee "$out/state"
  test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
  timeout --signal=TERM --kill-after=20s 480s "$python" -B evaluate.py "$out/head-coherent" mlp-factor "$out/$panel.json" "$panel" >"$out/$panel.log" 2>&1
done
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo COHERENT_TERMINAL_NO_PROMOTION | tee "$out/state"
