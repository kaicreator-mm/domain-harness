#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
# No waiting/reservation; a missing admitted pack or busy GPU stops the attempt.
if [[ $# -ne 3 ]]; then echo 'Usage: run-v100.sh approved-pack.json exact-pack-sha256 new-run-dir' >&2; exit 2; fi
sha256sum -c worker.sha256
test -f "$1"
exec timeout --signal=TERM --kill-after=20s 520s python3 -B run-native-fit.py "$1" "$2" "$3"
