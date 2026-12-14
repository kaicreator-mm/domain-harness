#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c repair.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-repair-transfer01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
test "$(cat "$base/r56-inventory-interaction01/state")" = INTERACTION_TERMINAL_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
idle() { test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100; }
for arm in fresh transfer; do
 echo "FIT_$arm" | tee "$out/state"
 idle
 if timeout --signal=TERM --kill-after=20s 600s "$python" -B fit.py "$arm" 300 "$PWD/train.jsonl" "$out/$arm" >"$out/$arm-fit.log" 2>&1; then
   echo "$arm FIT_COMPLETE"
 else
   rc=$?; echo "$arm FAILED_NO_RETRY $rc"; printf '%s\n' "$rc" >"$out/$arm.failed"
 fi
 idle
done
for arm in fresh transfer; do
 test ! -f "$out/$arm.failed" || continue
 echo "EVAL_$arm" | tee "$out/state"
 idle
 if timeout --signal=TERM --kill-after=20s 300s "$python" -B evaluate.py "$out" "$arm" "$out/$arm.json" >"$out/$arm-eval.log" 2>&1; then
   echo "$arm EVAL_COMPLETE"
 else
   rc=$?; echo "$arm EVAL_FAILED_NO_RETRY $rc"; printf '%s\n' "$rc" >"$out/$arm-eval.failed"
 fi
 idle
done
"$python" -B summarize.py "$out"
idle
echo REPAIR_TRANSFER_TERMINAL_NO_PROMOTION | tee "$out/state"
