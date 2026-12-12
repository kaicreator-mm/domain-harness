#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c stability.sha256
(cd ../postfit; sha256sum -c postfit.sha256)
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-inventory-stability01"
test "$(cat "$base/r56-inventory-postfit64-01/state")" = COMPARISON_TERMINAL_NO_PROMOTION
test "$(sha256sum "$base/r56-inventory-postfit64-01/summary.json"|cut -d' ' -f1)" = 9783a4d500f85d2ffc94d818cd800307bdfa62ea1a8f1f6ccbeeed852c402347
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo CUDA_OVERFLOW_SELFTEST | tee "$out/state"
(
  exec 8>"$HOME/.cache/v100-shared-lease/lease.lock"; flock -n 8
  exec 9>"$HOME/.cache/domain-harness/v100-smoke.lock"; flock -n 9
  test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
  timeout --signal=TERM --kill-after=15s 90s "$python" -B stable_amp.py cuda
)
for arm in joint-sft mlp-factor; do
  echo "FIT_$arm" | tee "$out/state"
  test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
  if timeout --signal=TERM --kill-after=30s 1200s "$python" -B train-stable.py "$arm" 600 "$PWD/train.jsonl" "$out/$arm" >"$out/$arm.log" 2>&1; then
    echo "$arm FIT_COMPLETE"
  else
    rc=$?; echo "$arm FAILED_NO_RETRY $rc"; printf '%s\n' "$rc" >"$out/$arm.failed"; exit "$rc"
  fi
done
for arm in joint-sft mlp-factor; do
  echo "EVAL_$arm" | tee "$out/state"
  test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
  timeout --signal=TERM --kill-after=20s 480s "$python" -B evaluate-stable.py "$out" "$arm" "$out/$arm-eval.json" >"$out/$arm-eval.log" 2>&1
done
echo STABILITY_MATCHED_DIAGNOSTIC_TERMINAL_NO_PROMOTION | tee "$out/state"
