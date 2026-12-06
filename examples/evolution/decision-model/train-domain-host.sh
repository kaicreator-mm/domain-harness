#!/usr/bin/env bash
# Trusted host launcher; arguments must come from an exact approved training plan.
set -euo pipefail
if [[ $# != 9 ]]; then echo 'usage: host RUNNER RUNNER_SHA PLAN PLAN_SHA TRAIN BASE PYTHON OUTPUT TIMEOUT_SECONDS' >&2; exit 64; fi
runner=$1 runner_sha=$2 plan=$3 plan_sha=$4 train=$5 base=$6 python=$7 output=$8 seconds=$9
[[ $seconds =~ ^[0-9]+$ && $seconds -gt 0 && $seconds -le 1700 ]]
[[ "$runner_sha" =~ ^[a-f0-9]{64}$ && "$plan_sha" =~ ^[a-f0-9]{64}$ ]]
test "$(sha256sum "$runner"|cut -d' ' -f1)" = "$runner_sha"
test "$(sha256sum "$plan"|cut -d' ' -f1)" = "$plan_sha"
test ! -e "$output"
test -d "$(dirname "$output")"
# Lease is inherited from existing DomainHarness GPU coordination; physical occupancy also required.
exec 9>"$HOME/.cache/domain-harness/v100-smoke.lock"
flock -n 9 || { echo GPU_LOCK_BUSY >&2; exit 73; }
apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | tr -d '[:space:]')
used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | tr -d '[:space:]')
[[ -z "$apps" && "$used" =~ ^[0-9]+$ && "$used" -lt 128 ]] || { echo GPU_BUSY >&2; exit 73; }
# Host selects a pinned specialist environment, including Laya PYTHONPATH.
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 USE_TF=0 CUDA_VISIBLE_DEVICES=0 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2
attempt="$(dirname "$output")/attempt-$(date -u +%Y%m%dT%H%M%S)-$$.log"
printf 'plan=%s\nrunner=%s\npre_gpu_mib=%s\n' "$plan_sha" "$runner_sha" "$used" > "$attempt"
set +e
timeout --kill-after=5s "$seconds" "$python" "$runner" --base "$base" --train "$train" --plan "$plan" --plan-sha "$plan_sha" --output "$output" 2>>"$attempt"
rc=$?
set -e
printf 'TRAIN_EXIT=%s\n' "$rc" >> "$attempt"
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv >> "$attempt" || true
exit "$rc"
