#!/usr/bin/env bash
# E08-D1 R2: download the 4 GGUF files (float + Q8_0 pairs) from pinned HF revisions
# Julia-1-GGUF  repo sha: 28ada03933a77bd332c197dc86fc2cb24e43b8f9
# laya-GGUF     repo sha: d481f236dfe356b8f9049653c45f9cfd1bc6c96a
set -x
set -euo pipefail
ROOT=/home/cc/e08-d1
MODELS="$ROOT/models"
mkdir -p "$MODELS" "$ROOT/logs"
DL="$ROOT/logs/download.log"

fetch() { # <repo> <rev> <file>
  local repo="$1" rev="$2" file="$3" out="$MODELS/$3"
  if [ -s "$out" ]; then echo "SKIP $file (exists)" | tee -a "$DL"; return 0; fi
  echo "GET $repo/resolve/$rev/$file" | tee -a "$DL"
  curl -fSL --retry 3 --retry-delay 5 -o "$out.part" \
    "https://huggingface.co/$repo/resolve/$rev/$file" 2>>"$DL"
  mv "$out.part" "$out"
}

# Julia-1: float reference = BF16 (only float in repo), pair Q8_0
fetch ggml-org/Julia-1-GGUF 28ada03933a77bd332c197dc86fc2cb24e43b8f9 Julia-1-BF16.gguf
fetch ggml-org/Julia-1-GGUF 28ada03933a77bd332c197dc86fc2cb24e43b8f9 Julia-1-Q8_0.gguf
# Laya: float reference = F16 (F16-embdQ8 excluded: hybrid quantized; BF16 present but F16 is the clean pair)
fetch andreilungeanu/laya-multilingual-GGUF d481f236dfe356b8f9049653c45f9cfd1bc6c96a Laya-Multilingual-F16.gguf
fetch andreilungeanu/laya-multilingual-GGUF d481f236dfe356b8f9049653c45f9cfd1bc6c96a Laya-Multilingual-Q8_0.gguf

cd "$MODELS"
sha256sum Julia-1-BF16.gguf Julia-1-Q8_0.gguf Laya-Multilingual-F16.gguf Laya-Multilingual-Q8_0.gguf | tee "$ROOT/logs/model-sha256.txt"
ls -la
echo MODELS_OK
