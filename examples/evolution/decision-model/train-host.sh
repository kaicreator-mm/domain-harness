#!/usr/bin/env bash
# Explicitly bounded trusted host launcher. No auto-retry or remote cancellation claim.
set -euo pipefail
R=$(cd "$(dirname "$0")" && pwd)
D=$HOME/.cache/domain-harness/e08-laya-smoke-d271d56
P=$HOME/.cache/mt-pruning/r29-k64-qlora-feas-v1/venv/bin/python
attempt="$R/host-attempt-$(date -u +%Y%m%dT%H%M%S)-$$.log"
exec 9>"$HOME/.cache/domain-harness/v100-smoke.lock"
if ! flock -n 9; then echo GPU_LOCK_BUSY | tee "$attempt" >&2; exit 73; fi
apps=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | tr -d '[:space:]')
used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | tr -d '[:space:]')
printf 'PRE_GPU_MEMORY_MIB=%s\nPRE_GPU_COMPUTE_PRESENT=%s\n' "$used" "$([[ -n "$apps" ]] && echo yes || echo no)" > "$attempt"
if [[ -n "$apps" || ! "$used" =~ ^[0-9]+$ || "$used" -ge 128 ]]; then echo GPU_BUSY | tee -a "$attempt" >&2; exit 73; fi
test ! -e "$R/actual"
test "$(sha256sum "$R/train-technical-v6.py"|cut -d' ' -f1)" = 4e754c9249186d84878147ce04e29107b13fa262e5a811bb522e446d178dfd47
export PYTHONPATH="$D/trainer-update-control/vendor-fixed" HF_HOME="$D/hf-cache" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 USE_TF=0 CUDA_VISIBLE_DEVICES=0 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2
set +e
timeout --kill-after=5s 105s "$P" "$R/train-technical-v6.py" --base "$D/model" --train "$R/technical-v6-train.jsonl" --train-sha 62baf30e6a1147477eef142ba45440f2309a96fb3a19d0b73ac5a6fa1033ffef --output "$R/actual" 2>>"$attempt"
rc=$?
set -e
echo "TRAIN_EXIT=$rc" >> "$attempt"
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv >> "$attempt"
exit "$rc"
