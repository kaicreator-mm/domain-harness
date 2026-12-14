#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c witness.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-runtime-requalification02"
test "$(cat "$base/r56-quantized-readout01/state")" = HOLD_EXIT_1_NO_RETRY
test "$(cat "$base/r56-runtime-requalification01/state")" = HOLD_EXIT_1_NO_RETRY
test ! -e "$base/r56-runtime-requalification01/actual/native.log"
test ! -e "$base/r56-runtime-requalification01/actual/features.bin"
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
echo WAIT_GPU_IDLE | tee "$out/state"
deadline=$((SECONDS+600))
while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
 test "$SECONDS" -lt "$deadline";sleep 5
done
echo HISTORICAL_WITNESS | tee "$out/state"
timeout --signal=TERM --kill-after=30s 240s /usr/bin/python3 -B witness.py "$out/actual"
echo WITNESS_TERMINAL_SCOPED_NO_PROMOTION | tee "$out/state"
