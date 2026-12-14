#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c worker.sha256
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
test "$(sha256sum "$HOME/.cache/domain-harness/venvs/dm2-cu121/requirements.lock"|cut -d' ' -f1)" = 337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2
base="$HOME/.cache/domain-harness/v01110"
prior="$base/r56-inventory-author-pilot-7631662795-recovery01"
out="$base/r56-inventory-factorized01"
test "$(cat "$prior/contrasts.state")" = AUTHOR_CONTRASTS_COMPLETE_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
for arm in head mlp-head; do
  echo "RUN_$arm" | tee "$out/state"
  timeout --signal=TERM --kill-after=30s 1200s "$python" -B fit-factorized-intent.py "$arm" "$prior" "$out/$arm"
done
echo FACTORIZED_AUTHOR_DIAGNOSTIC_COMPLETE_NO_PROMOTION | tee "$out/state"
