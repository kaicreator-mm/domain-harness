#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c worker.sha256
base="$HOME/.cache/domain-harness/v01110"
prior="$base/r56-inventory-author-pilot-7631662795"
campaign="$base/r56-inventory-author-pilot-7631662795-recovery01"
model="$base/r56-cpm2-fp16-42433e90"
manifest="$model.manifest.json"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
test -x "$python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 PIP_CACHE_DIR="$HOME/.cache/pip" PIP_DISABLE_PIP_VERSION_CHECK=1
test "$(sha256sum "$HOME/.cache/domain-harness/venvs/dm2-cu121/requirements.lock" | cut -d' ' -f1)" = 337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2
# Recover only the previously interrupted pre-training phase. Never restart a
# consumed GPU attempt; preserve old directory, zero verified actual step cost.
test "$(cat "$prior/state")" = HOLD_EXIT_1_NO_RETRY
test ! -e "$prior/attention" && test ! -e "$prior/attention.claimed" && test ! -e "$prior/base.json"
mkdir "$campaign"
exec >>"$campaign/service.log" 2>&1
trap 'rc=$?; if (( rc != 0 )); then printf "HOLD_EXIT_%s_NO_RETRY\n" "$rc" > "$campaign/state"; fi' EXIT
echo "RECOVERY_VERIFY_CACHED_MODEL" | tee "$campaign/state"
if ! test -s "$manifest"; then
    timeout --signal=TERM --kill-after=10s 300s "$python" -B seal-cached-model.py "$model" "$manifest"
fi
msha=$(sha256sum "$manifest" | cut -d' ' -f1)
pack="$PWD/author-pilot-pack.json"; dev="$PWD/author-pilot-dev.json"
psha=$(sha256sum "$pack" | cut -d' ' -f1)
dsha=$(sha256sum "$dev" | cut -d' ' -f1)
test "$psha" = 238058ca88b2229ab108345f5c1b787bddd6f3bf6604c0d6af0b874adb57368e
test "$dsha" = 4cc0b173854ccacae91f9586bba7439da0db73a5ceb28521d75822de66eebede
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
