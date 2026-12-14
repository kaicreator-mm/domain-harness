#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c worker.sha256
base="$HOME/.cache/domain-harness/v01110"
model="$base/r56-cpm2-fp16-42433e90"
manifest="$model.manifest.json"
campaign="$base/r56-inventory-author-pilot-7631662795"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
test -x "$python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 PIP_CACHE_DIR="$HOME/.cache/pip" PIP_DISABLE_PIP_VERSION_CHECK=1
test "$(sha256sum "$HOME/.cache/domain-harness/venvs/dm2-cu121/requirements.lock" | cut -d' ' -f1)" = 337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2
mkdir "$campaign"
# Actual stage outputs are in the single campaign directory; no retry.
printf 'WAITING_FOR_EXACT_MODEL_MANIFEST\n' | tee "$campaign/state"
trap 'rc=$?; if (( rc != 0 )); then printf "HOLD_EXIT_%s_NO_RETRY\n" "$rc" > "$campaign/state"; fi' EXIT
deadline=$((SECONDS+1800))
while ! test -s "$manifest"; do
  (( SECONDS < deadline )) || { echo MODEL_ACQUISITION_TIMEOUT; exit 1; }
  sleep 15
done
msha=$(sha256sum "$manifest" | cut -d' ' -f1)
pack="$PWD/author-pilot-pack.json"; dev="$PWD/author-pilot-dev.json"
psha=$(sha256sum "$pack" | cut -d' ' -f1)
dsha=$(sha256sum "$dev" | cut -d' ' -f1)
echo "BASELINE_AUTHOR_DEV" | tee "$campaign/state"
timeout --signal=TERM --kill-after=20s 360s "$python" -B eval-author-pilot.py "$model" "$manifest" "$msha" "$dev" "$dsha" "$campaign/base.json"
correct=$("$python" -c 'import json,sys;print(json.load(open(sys.argv[1]))["correct"])' "$campaign/base.json")
if [[ "$correct" = 8 ]]; then echo BASELINE_SUFFICIENT_NO_FIT | tee "$campaign/state"; exit 0; fi
echo ATTENTION_LORA_PILOT | tee "$campaign/state"
bash run-stage.sh "$campaign" attention "$pack" "$psha" "$model" "$manifest" "$msha" 300
adapter="$campaign/attention/adapter.safetensors"
asha=$(sha256sum "$adapter" | cut -d' ' -f1)
echo ADAPTER_AUTHOR_DEV | tee "$campaign/state"
timeout --signal=TERM --kill-after=20s 360s "$python" -B eval-author-pilot.py "$model" "$manifest" "$msha" "$dev" "$dsha" "$campaign/adapted.json" "$adapter" "$asha"
echo AUTHOR_PILOT_COMPLETE_NO_AUTOMATIC_PROMOTION | tee "$campaign/state"
