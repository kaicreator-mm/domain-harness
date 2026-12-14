#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c retention.sha256
(cd ../stability; sha256sum -c stability.sha256)
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-inventory-balanced01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
test "$(cat "$base/r56-inventory-contrast64-01/state")" = CONTRAST_TERMINAL_NO_PROMOTION
test "$(cat "$base/r56-inventory-stability01/state")" = STABILITY_MATCHED_DIAGNOSTIC_TERMINAL_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
"$python" -B build-balanced.py "$base/r56-inventory-unattended01/corpus/train.jsonl" ../stability/train.jsonl "$out/train.jsonl" > "$out/train-manifest.json"
test "$(sha256sum "$out/train.jsonl"|cut -d' ' -f1)" = 2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5
for arm in joint-sft mlp-factor; do
  echo "FIT_$arm" | tee "$out/state"
  test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
  timeout --signal=TERM --kill-after=30s 1200s "$python" -B train-balanced.py "$arm" 600 "$out/train.jsonl" "$out/$arm" >"$out/$arm.log" 2>&1
done
echo BALANCED_FIT_TERMINAL_EVAL_PENDING | tee "$out/state"
