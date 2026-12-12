#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c worker.sha256
# One attempt per stage at an explicit persistent campaign directory. No retry,
# no automatic next-stage promotion. Use absolute paths for all inputs.
if [[ $# -lt 8 || $# -gt 10 ]]; then
  echo 'Usage: run-stage.sh campaign_dir stage pack.json pack_sha model_dir model_manifest.json manifest_sha cap_seconds [initial_adapter initial_sha]' >&2; exit 2
fi
campaign=$1; stage=$2; pack=$3; packsha=$4; model=$5; manifest=$6; msha=$7; cap=$8
[[ "$campaign" = /* && "$pack" = /* && "$model" = /* && "$manifest" = /* ]]
case "$stage" in attention|mlp|joint|multitask|hard-and-retention|successor) ;; *) exit 2;; esac
mkdir -p "$campaign"
# Lock only this research campaign, not the GPU. Each stage worker acquires GPU locks.
exec 9>"$campaign/campaign.lock"; flock -n 9
# Validate all recorded stages are terminal and their cost is retained. A lost receipt
# holds the campaign; failed/partial runs are never silently restarted.
python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
test -x "$python"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1 PIP_CACHE_DIR="$HOME/.cache/pip" PIP_DISABLE_PIP_VERSION_CHECK=1
test "$(sha256sum "$HOME/.cache/domain-harness/venvs/dm2-cu121/requirements.lock" | cut -d' ' -f1)" = 337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2
"$python" -B - "$campaign" "$stage" "$cap" <<'PY'
import sys,pathlib,json,math
p=pathlib.Path(sys.argv[1]);stage=sys.argv[2];cap=float(sys.argv[3])
q=json.load(open('queue.json'));stages={s['id']:s for s in q['stages']}
assert stage in stages and 0<cap<=stages[stage]['seconds']
total=0.
for d in p.iterdir():
 if not d.is_dir():continue
 assert d.name in stages and (d/'receipt.json').is_file(), 'MISSING_STAGE_RECEIPT'
 x=json.loads((d/'receipt.json').read_text());assert x.get('stage')==d.name
 assert x.get('status')=='ACTUAL_INTERNAL_LORA_STAGE_COMPLETE','CAMPAIGN_HOLD'
 v=x['stepSeconds'];assert isinstance(v,(int,float)) and math.isfinite(v) and 0<=v<=stages[d.name]['seconds']
 total+=v
assert not (p/stage).exists() and not (p/(stage+'.claimed')).exists(),'STAGE_ALREADY_ATTEMPTED'
assert total+cap<=q['gpu_training_budget_seconds'],'CUMULATIVE_BUDGET'
assert not any(x.is_file() and x.suffix=='.claimed' and not (p/x.stem/'receipt.json').is_file() for x in p.iterdir()),'UNRESOLVED_CLAIM'
if stages[stage]['initial']!='base':
 # Exact externally evaluated positive predecessor receipt required, not train loss.
 e=p/(stage+'.predecessor.json')
 assert e.is_file(),'PREDECESSOR_EVALUATION_REQUIRED'
 r=json.loads(e.read_text());assert r.get('disposition')=='POSITIVE_MATCHED_DEV' and r.get('successor')==stage and r.get('adapterSHA256'),'PREDECESSOR_HOLD'
with (p/(stage+'.claimed')).open('x') as f:json.dump({'stage':stage,'capSeconds':cap,'priorStepSeconds':total},f)
PY
args=(--stage "$stage" --pack "$pack" --pack-sha "$packsha" --model "$model" --model-manifest "$manifest" --model-manifest-sha "$msha" --out "$campaign/$stage" --seconds "$cap")
if [[ $# -eq 10 ]]; then
  [[ "$("$python" -B -c 'import json,sys;print(json.load(open(sys.argv[1]))["adapterSHA256"])' "$campaign/$stage.predecessor.json")" = "${10}" ]]
  args+=(--initial-adapter "$9" --initial-sha "${10}")
fi
# Overall wall cap is separate and larger than step budget. The GPU worker
# releases locks on exit; no retry or idle wait. SIGTERM writes partial receipt.
exec timeout --signal=TERM --kill-after=30s "$("$python" -c 'import math,sys;print(math.ceil(float(sys.argv[1])+1800))' "$cap")s" "$python" -B train.py "${args[@]}"
