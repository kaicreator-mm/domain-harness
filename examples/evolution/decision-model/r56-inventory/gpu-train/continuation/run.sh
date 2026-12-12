#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c continuation.sha256
(cd ../retention; sha256sum -c retention.sha256)
(cd ../stability; sha256sum -c stability.sha256)
(cd ../postfit; sha256sum -c postfit.sha256)
(cd ../contrast; sha256sum -c contrast.sha256)
base="$HOME/.cache/domain-harness/v01110"
balanced="$base/r56-inventory-balanced01"
out="$base/r56-inventory-continuation01"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo WAIT_BALANCED_FIT | tee "$out/state"
# Wait without acquiring GPU or shared device lock. Bounded predecessor wait.
deadline=$((SECONDS+2700))
while [[ "$(cat "$balanced/state")" != BALANCED_FIT_TERMINAL_EVAL_PENDING ]]; do
  test "$SECONDS" -lt "$deadline"
  systemctl --user is-active --quiet dh-r56-inventory-balanced01.service
  sleep 5
done
# Confirm process release before first GPU task.
for i in {1..15}; do
  if ! systemctl --user is-active --quiet dh-r56-inventory-balanced01.service; then break; fi
  sleep 2
done
! systemctl --user is-active --quiet dh-r56-inventory-balanced01.service
test "$(systemctl --user show dh-r56-inventory-balanced01.service -p Result --value)" = success
test "$(sha256sum "$balanced/train.jsonl"|cut -d' ' -f1)" = 2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5
idle() { test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100; }
run_eval() {
  local recipe="$1" camp="$2" arm="$3" panel="$4" rc
  echo "EVAL_${recipe}_${arm}_$panel" | tee "$out/state"
  idle
  if timeout --signal=TERM --kill-after=20s 480s "$python" -B evaluate.py "$camp" "$arm" "$out/$recipe-$arm-$panel.json" "$panel" >"$out/$recipe-$arm-$panel.log" 2>&1; then
    echo "$recipe $arm $panel COMPLETE"
  else
    rc=$?; echo "$recipe $arm $panel FAILED_NO_RETRY $rc"; printf '%s\n' "$rc" >"$out/$recipe-$arm-$panel.failed"
  fi
  idle
}
for arm in joint-sft mlp-factor; do
  for panel in dev contrast; do run_eval balanced "$balanced" "$arm" "$panel"; done
done
# Fixed independent low-LR comparison, no result-dependent threshold or promotion.
# Do not add new fit if prerequisite evaluation did not complete.
for arm in joint-sft mlp-factor; do
  for panel in dev contrast; do test -f "$out/balanced-$arm-$panel.json"; done
done
mkdir "$out/r56-inventory-low-lr01"
low="$out/r56-inventory-low-lr01"
for arm in joint-sft mlp-factor; do
  echo "FIT_LOW_LR_$arm" | tee "$out/state"
  idle
  if timeout --signal=TERM --kill-after=30s 1200s "$python" -B train-low-lr.py "$arm" 600 "$balanced/train.jsonl" "$low/$arm" >"$out/low-lr-$arm-fit.log" 2>&1; then
    echo "LOW_LR $arm COMPLETE"
    for panel in dev contrast; do run_eval low-lr "$low" "$arm" "$panel"; done
  else
    rc=$?; echo "LOW_LR $arm FAILED_NO_RETRY $rc"; printf '%s\n' "$rc" >"$out/low-lr-$arm-fit.failed"
    idle
  fi
done
"$python" -B compare.py "$out"
idle
echo CONTINUATION_TERMINAL_NO_PROMOTION | tee "$out/state"
