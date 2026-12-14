#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c witness.sha256
base="$HOME/.cache/domain-harness/v01110"
out="$base/r56-portfolio-witness01"
test "$(cat "$base/r56-runtime-requalification02/state")" = WITNESS_TERMINAL_SCOPED_NO_PROMOTION
mkdir "$out"
exec >>"$out/service.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "HOLD_EXIT_${rc}_NO_RETRY" > "$out/state"; fi' EXIT
for m in gemma-4-12b minicpm5-15b-a2.5b; do
 echo "WAIT_$m" | tee "$out/state"
 deadline=$((SECONDS+600))
 while [[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -ge 100 ]]; do
  test "$SECONDS" -lt "$deadline";sleep 5
 done
 mkdir "$out/$m"
 echo "WITNESS_$m" | tee "$out/state"
 timeout --signal=TERM --kill-after=30s 360s /usr/bin/python3 -B witness.py "$m" "$out/$m"
 test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
done
echo PORTFOLIO_WITNESS_TERMINAL_NO_PROMOTION | tee "$out/state"
