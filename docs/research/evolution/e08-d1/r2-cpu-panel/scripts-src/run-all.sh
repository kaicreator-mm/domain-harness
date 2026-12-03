#!/usr/bin/env bash
# E08-D1 R2 orchestrator: 4 combos sequentially, each in a FRESH isolated netns
# (llama-server + node harness both inside => loopback-only stack, offline by construction).
# Order per contract: Q8 pair first, then float references.
set -x
ROOT=/home/cc/e08-d1
M="$ROOT/models"
R="$ROOT/receipts"
SCRIPTS="$ROOT/scripts"
mkdir -p "$R" "$ROOT/serverlogs"

run_combo() { # <gguf> <tag> <receipt>
  local gguf="$1" tag="$2" receipt="$R/$3"
  if [ -s "$receipt" ]; then echo "SKIP $tag (receipt exists)"; return 0; fi
  timeout -k 10 900 sudo -n unshare -n bash -c \
    "ip link set lo up; exec bash $SCRIPTS/run-inner.sh '$gguf' '$tag' '$receipt'" \
    > "$ROOT/serverlogs/$tag.outer.log" 2>&1
  echo "COMBO $tag rc=$?"
}

run_combo "$M/Julia-1-Q8_0.gguf"          Julia-1-Q8_0   julia-q8.json
run_combo "$M/Laya-Multilingual-Q8_0.gguf" Laya-Q8_0     laya-q8.json
run_combo "$M/Julia-1-BF16.gguf"          Julia-1-BF16   julia-bf16.json
run_combo "$M/Laya-Multilingual-F16.gguf" Laya-F16       laya-f16.json

# ownership fix (unshare ran as root) + receipt hashes
sudo -n chown -R cc:cc "$R" "$ROOT/serverlogs"
sha256sum "$R"/*.json 2>/dev/null | tee "$ROOT/logs/receipt-sha256.txt"
echo RUN_ALL_DONE
