#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c residual.sha256
base="$HOME/.cache/domain-harness/v01110"
prior="$base/r56-shared-adapter01"
out="$base/r56-repair-residual01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
test -f "$out/receipt.json"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo WAIT_SHARED | tee "$out/state"
deadline=$((SECONDS+2200))
while [[ "$(cat "$prior/state")" != SHARED_TERMINAL_NO_PROMOTION ]]; do
 test "$SECONDS" -lt "$deadline"
 systemctl --user is-active --quiet dh-r56-shared-adapter01.service
 sleep 5
done
for i in {1..15}; do
 if ! systemctl --user is-active --quiet dh-r56-shared-adapter01.service; then break; fi
 sleep 2
done
! systemctl --user is-active --quiet dh-r56-shared-adapter01.service
test "$(systemctl --user show dh-r56-shared-adapter01.service -p Result --value)" = success
echo EVAL_RANK4 | tee "$out/state"
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
timeout --signal=TERM --kill-after=20s 180s "$python" -B evaluate.py "$out" rank4 "$out/dev.json" >"$out/eval.log" 2>&1
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo RESIDUAL_TERMINAL_NO_PROMOTION | tee "$out/state"
