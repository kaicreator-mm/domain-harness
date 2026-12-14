#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c evidence.sha256
out="$HOME/.cache/domain-harness/v01110/r56-shallow-evidence01"
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc)); then echo "HOLD_EXIT_$rc" > "$out/state"; fi' EXIT
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
echo WAIT_PREDECESSOR > "$out/state"
prev="$HOME/.cache/domain-harness/v01110/r56-physical-shallow-lora01"
deadline=$((SECONDS+300))
while [[ ! -f "$prev/summary.json" ]] || [[ "$(cat "$prev/state")" != PHYSICAL_SHALLOW_LORA_TERMINAL ]]; do
 test "$SECONDS" -lt "$deadline"
 if [[ -f "$prev/state" ]] && grep -q "^HOLD_EXIT_" "$prev/state"; then exit 1; fi
 sleep 3
done
for d in 10 18; do
 echo "TRAIN_DEPTH_$d" > "$out/state"
 mkdir "$out/depth$d"
 timeout --signal=TERM --kill-after=20s 270s "$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python" -B experiment.py "$out/depth$d" "$d"
done
echo SHALLOW_EVIDENCE_TERMINAL > "$out/state"
