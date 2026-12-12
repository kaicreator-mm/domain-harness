#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c postfit.sha256
base="$HOME/.cache/domain-harness/v01110"
camp="$base/r56-inventory-unattended01"
out="$base/r56-inventory-postfit64-01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
test "$(sha256sum "$camp/campaign.json"|cut -d' ' -f1)" = 16246c3a5aa96353a7cb94b8f19bef6f8b4c4352fc79a862ad715fdbf53723cc
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
# Evaluate all seven on the same full frozen panel. No training.
for arm in base attention-sft mlp-sft joint-sft mlp-factor mlp-factor-ask deep-mlp-sft; do
  echo "EVAL_$arm" | tee "$out/state"
  test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
  if timeout --signal=TERM --kill-after=20s 480s "$python" -B reload-evaluate.py "$camp" "$arm" "$out/$arm.json" >"$out/$arm.log" 2>&1; then
    echo "$arm COMPLETE"
  else
    rc=$?; echo "$arm FAILED_NO_RETRY $rc"
    printf '%s\n' "$rc" >"$out/$arm.failed"
  fi
done
"$python" -B summarize.py "$out"
echo COMPARISON_TERMINAL_NO_PROMOTION | tee "$out/state"
