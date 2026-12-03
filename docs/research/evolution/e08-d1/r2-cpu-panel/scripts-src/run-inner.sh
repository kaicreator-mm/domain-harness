#!/usr/bin/env bash
# E08-D1 R2 run-inner: runs INSIDE an isolated netns (loopback only, no external routes).
# Usage: run-inner.sh <gguf-path> <tag> <receipt-path>
set -x
GGUF="$1"; TAG="$2"; RECEIPT="$3"
ROOT=/home/cc/e08-d1
BIN="$ROOT/llama.cpp/build/bin"
NODE="$ROOT/bin/node/bin/node"
LOG="$ROOT/serverlogs/$TAG.log"
REPORT="$ROOT/serverlogs/$TAG.runreport.txt"

echo "=== combo $TAG start $(date -Is) ===" | tee "$REPORT"

# offline witness: external curl MUST fail inside this netns
EXT_RC=0
curl -s --max-time 5 -o /dev/null https://huggingface.co || EXT_RC=$?
echo "offline_witness_external_curl_rc=$EXT_RC (nonzero = external net unreachable, expected)" | tee -a "$REPORT"

# selftest (no server involved)
"$NODE" "$ROOT/harness/dh-e08-d1.mjs" --selftest 2>&1 | tee "$ROOT/serverlogs/$TAG.selftest.txt"

# GGUF metadata dump (independent KV parser; v1.1.0 has no standalone llama-gguf)
"$NODE" "$ROOT/scripts/parse-gguf.mjs" "$GGUF" "$ROOT/serverlogs/$TAG.gguf-meta.json" 2>&1 | tee -a "$REPORT"

# cold-load timing: start -> first healthy /health 200
START_NS=$(date +%s%N)
"$BIN/llama-server" -m "$GGUF" -ngl 0 -c 1024 -b 1024 -ub 1024 --host 127.0.0.1 --port 8080 > "$LOG" 2>&1 &
SPID=$!
echo "server_pid=$SPID" >> "$REPORT"

COLDLOAD_MS=""
for i in $(seq 1 600); do
  CODE=$(curl -s --max-time 2 -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/health 2>/dev/null || true)
  if [ "$CODE" = "200" ]; then
    NOW_NS=$(date +%s%N); COLDLOAD_MS=$(( (NOW_NS-START_NS)/1000000 )); break
  fi
  kill -0 "$SPID" 2>/dev/null || { echo "SERVER_DIED_DURING_LOAD" | tee -a "$REPORT"; tail -40 "$LOG"; exit 3; }
  sleep 0.5
done
if [ -z "$COLDLOAD_MS" ]; then echo "HEALTH_TIMEOUT_300S" | tee -a "$REPORT"; tail -40 "$LOG"; kill "$SPID" 2>/dev/null; exit 3; fi
echo "cold_load_ms=$COLDLOAD_MS" | tee -a "$REPORT"

# panel run (48 measured requests after 1 warmup; script refuses overwrite via wx flag)
"$NODE" "$ROOT/harness/dh-e08-d1.mjs" http://127.0.0.1:8080 "$TAG" "$RECEIPT" 2>&1 | tee "$ROOT/serverlogs/$TAG.harness.txt"
HARNESS_RC=${PIPESTATUS[0]}
echo "harness_rc=$HARNESS_RC" | tee -a "$REPORT"

# peak memory BEFORE killing server
grep -E "VmHWM|VmPeak|VmRSS" /proc/"$SPID"/status 2>/dev/null | tee -a "$REPORT" || echo "proc-status-unavailable(server exited?)" | tee -a "$REPORT"

kill "$SPID" 2>/dev/null
wait "$SPID" 2>/dev/null
echo "=== combo $TAG done $(date -Is) harness_rc=$HARNESS_RC ===" | tee -a "$REPORT"
exit "$HARNESS_RC"
