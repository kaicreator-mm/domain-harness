#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum -c worker.sha256
base="$HOME/.cache/domain-harness/v01110"
campaign="$base/r56-inventory-author-pilot-7631662795-recovery01"
model="$base/r56-cpm2-fp16-42433e90"
manifest="$model.manifest.json"
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
test -x "$python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 PIP_CACHE_DIR="$HOME/.cache/pip" PIP_DISABLE_PIP_VERSION_CHECK=1
test "$(sha256sum "$HOME/.cache/domain-harness/venvs/dm2-cu121/requirements.lock" | cut -d' ' -f1)" = 337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2
test "$(cat "$campaign/state")" = AUTHOR_PILOT_COMPLETE_NO_AUTOMATIC_PROMOTION
test ! -e "$campaign/mlp.claimed" && test ! -e "$campaign/joint.claimed"
exec >>"$campaign/contrasts.log" 2>&1
trap 'rc=$?; if ((rc!=0)); then echo "CONTRAST_HOLD_EXIT_${rc}_NO_RETRY" > "$campaign/contrasts.state"; fi' EXIT
msha=3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844
psha=238058ca88b2229ab108345f5c1b787bddd6f3bf6604c0d6af0b874adb57368e
dsha=4cc0b173854ccacae91f9586bba7439da0db73a5ceb28521d75822de66eebede
pack="$PWD/author-pilot-pack.json";dev="$PWD/author-pilot-dev.json"
for arm in mlp joint; do
    echo "FIT_$arm" | tee "$campaign/contrasts.state"
    bash run-stage.sh "$campaign" "$arm" "$pack" "$psha" "$model" "$manifest" "$msha" 300
    ad="$campaign/$arm/adapter.safetensors";asha=$(sha256sum "$ad"|cut -d' ' -f1)
    echo "EVAL_$arm" | tee "$campaign/contrasts.state"
    timeout --signal=TERM --kill-after=20s 360s "$python" -B eval-author-pilot.py "$model" "$manifest" "$msha" "$dev" "$dsha" "$campaign/$arm-dev.json" "$ad" "$asha" "$arm"
    "$python" -B compare-author-arms.py "$campaign" "$dev"
done
echo AUTHOR_CONTRASTS_COMPLETE_NO_PROMOTION | tee "$campaign/contrasts.state"
