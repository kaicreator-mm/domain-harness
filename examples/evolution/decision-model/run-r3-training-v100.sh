#!/usr/bin/env bash
# Runs on V100 only. Invoke once with an admitted pinned plan; existing host
# lock and physical occupancy check owns GPU admission. No automatic retries.
set -euo pipefail
[[ $# == 9 ]] || { echo 'usage: RUN_DIR NODE PYTHON LAYA_VENDOR HF_HOME ORIGINAL_BASE PROFILE PLAN TRAIN' >&2; exit 64; }
root=$1 node=$2 python=$3 vendor=$4 hf=$5 base=$6 profile=$7 plan=$8 train=$9
cd "$root"
profile=$(realpath "$profile");plan=$(realpath "$plan");train=$(realpath "$train")
plan_sha=$(sha256sum "$plan"|cut -d' ' -f1)
runner_sha=e92eccfa65bd838725d8a8f5c72437c9701ea873e406c9ef83b3c9d7e2b709a2
test "$(sha256sum src/train-domain.py|cut -d' ' -f1)" = "$runner_sha"
test "$(sha256sum src/train-domain-host.sh|cut -d' ' -f1)" = 36be0a71147e83905be75be55c9cd82ed3fa2c707008cc35e08451e7c095513e
test "$(sha256sum src/run-domain-workflow.mjs|cut -d' ' -f1)" = 3be06381057ef617343e5712e857cd7e13d744ce16f4735a470265819680a88d
"$node" --input-type=module -e 'import {readFileSync} from "node:fs"; import {createHash} from "node:crypto"; import assert from "node:assert/strict";const [p,t,x]=process.argv.slice(1);const hash=p=>createHash("sha256").update(readFileSync(p)).digest("hex");const plan=JSON.parse(readFileSync(x));assert.equal(hash(p),plan.profileSha256);assert.equal(hash(t),plan.trainSha256);assert.equal(plan.status,"PREPARED_NOT_TRAINED");' "$profile" "$train" "$plan"
export PYTHONPATH="$vendor" HF_HOME="$hf"
test ! -e actual-r3 && test ! -e workflow-result-r3.json
"$node" src/run-domain-workflow.mjs "$plan_sha" 650000 bash "$root/src/train-domain-host.sh" "$root/src/train-domain.py" "$runner_sha" "$plan" "$plan_sha" "$train" "$base" "$python" "$root/actual-r3" 600 > workflow-result-r3.json
"$python" -c 'import json;w=json.load(open("workflow-result-r3.json"));r=json.load(open("actual-r3/receipt.json"));assert w["status"]=="COMPLETE" and w["value"]==r;print(json.dumps({k:r[k] for k in ["status","plan_sha256","train_rows","families","losses","planned_updates","actual_updates","skipped_updates","changed_tensors","memory","seconds","checkpoint_files","quality"]}))'
