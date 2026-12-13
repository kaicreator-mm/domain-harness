#!/bin/bash
# M04-L2 two-stage real execution, host side. Owner-admitted single operation
# (owner-admission-receipt.json, identity pinned in model-backend.mjs).
# Self-verifies every job file against admission-time hashes, then runs the two
# model arms each with its own scorer lifecycle. One attempt per arm, no retry,
# no automatic re-run: a failed arm leaves its failure output in place.
set -euo pipefail
cd "$(dirname "$0")"

sha256sum -c <<'PINS'
5e74e7231447099c45fec4897ae62b9e479e24d8322f5fdd94c2a3fb14f00920  ../owner-admission-receipt.json
9b635d85d6eea000d9703a0e2d70edf92a6e908ce15f2e25713dc117a983dc56  ../model-backend.mjs
82771c2fde3f98028f8de24df2df5122adb6e3f5fc91a9d0a35496b2f8e57573  ../report-store.mjs
23f4e5a78e8b3a68255a1dbc526a2c8d76553f5c97191b28d1182bc4dce7188f  ../evaluate.mjs
634e3ff8966f47da08ffd24bc0529a789250e56bc5d430bf87f28cb73aaeed53  ../two-stage.mjs
8a06ea3426556dc4a8d3aa0553cf5b2ac704fe57062d9ae2b401dec7c195141d  model-scorer.py
5ec6964534b6ccc3f0a0cadc0ba486b465e781fed8a7d20908f10f2877abbc6d  run-two-stage-real.mjs
6716d7f863469462e00a586144832f2a3bd4b77c8219d00a7e6d38751189ea50  ../../dev-input.json
dcecc2b24f9cb79123a3eefc2b292e620e7aa83a8d73aad7fe20e55547bb593a  ../../dev-source.json
306440d87622347e2e9d547d20c3052cd79c25b639dece4738d525e659a19713  ../../dev-reference.json
PINS

python="$HOME/.cache/domain-harness/venvs/dm2-cu121/bin/python"
test -x "$python" || { echo "missing pinned venv python: $python" >&2; exit 2; }
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
export PYTHONNOUSERSITE=1

NODE_BIN="${NODE_BIN:-$(command -v node || true)}"
test -n "$NODE_BIN" || { echo "node not found on PATH; set NODE_BIN" >&2; exit 2; }
NODE_MAJOR="$("$NODE_BIN" -p 'process.versions.node.split(".")[0]')"
test "$NODE_MAJOR" -ge 22 || { echo "node >= 22 required (node:sqlite), got $("$NODE_BIN" -v)" >&2; exit 2; }

BASE="${BASE_DIR:-$HOME/.cache/domain-harness/v01110/r56-cpm2-fp16-42433e90}"
BUNDLE="${BUNDLE_DIR:-$HOME/.cache/domain-harness/v01110/r56-education-standalone-multicap01/bundle}"
test -d "$BASE" || { echo "missing pinned base: $BASE" >&2; exit 2; }
test -d "$BUNDLE" || { echo "missing pinned bundle: $BUNDLE" >&2; exit 2; }

wait_ready() { # logfile timeout_s
  local n=0
  while [ "$n" -lt "$2" ]; do
    grep -q '^SCORER_READY ' "$1" 2>/dev/null && grep -q 'port' "$1" && return 0
    kill -0 "$SCORER" 2>/dev/null || { echo "scorer exited early:" >&2; tail -20 "$1" >&2; return 1; }
    sleep 1; n=$((n+1))
  done
  echo "scorer not ready in ${2}s:" >&2; tail -20 "$1" >&2; return 1
}

run_arm() { # arm receipt
  local arm="$1" receipt="$2"
  rm -f "scorer-$arm.log"
  "$python" model-scorer.py --bundle "$BUNDLE" --base "$BASE" --arm "$arm" --port 0 \
    > "scorer-$arm.log" 2>&1 &
  SCORER=$!
  trap 'kill $SCORER 2>/dev/null || true' EXIT
  wait_ready "scorer-$arm.log" 180 || exit 3
  local port; port=$("$NODE_BIN" -e 'const l=require("fs").readFileSync(process.argv[1],"utf8").split("\n").find(x=>x.startsWith("SCORER_READY "));console.log(JSON.parse(l.slice(13)).port)' "scorer-$arm.log")
  "$NODE_BIN" run-two-stage-real.mjs --arm "$arm" --scorer "http://127.0.0.1:$port" --out "$receipt"
  kill "$SCORER" 2>/dev/null || true; wait "$SCORER" 2>/dev/null || true; trap - EXIT
}

run_arm typed-head receipt-typed-head.json
run_arm typed-lora receipt-typed-lora.json
echo "DONE receipts: $(pwd)/receipt-typed-head.json $(pwd)/receipt-typed-lora.json"
