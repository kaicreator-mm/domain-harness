#!/usr/bin/env bash
# E08-D1 R2 env setup on CC-LAN200: cmake + pinned llama.cpp v1.1.0 (CPU-only) + node v22
set -x
set -euo pipefail
ROOT=/home/cc/e08-d1
mkdir -p "$ROOT/logs" "$ROOT/bin" "$ROOT/models" "$ROOT/receipts" "$ROOT/serverlogs"

# 1. cmake via apt (passwordless sudo)
if ! command -v cmake >/dev/null 2>&1; then
  sudo -n apt-get update -qq
  sudo -n apt-get install -y -qq cmake
fi
cmake --version | head -1

# 2. pinned llama.cpp source at tag v1.1.0
cd "$ROOT"
if [ ! -d llama.cpp ]; then
  git clone --depth 1 --branch v1.1.0 https://github.com/ggml-org/llama.cpp
fi
git -C llama.cpp rev-parse HEAD > logs/llamacpp-commit.txt
git -C llama.cpp describe --tags --always >> logs/llamacpp-commit.txt

# 3. CPU-only build (no CUDA/Vulkan/HIP on this box anyway; be explicit)
if [ ! -x llama.cpp/build/bin/llama-server ]; then
  cmake -S llama.cpp -B llama.cpp/build -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DGGML_HIP=OFF -DGGML_BLAS=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON -DCMAKE_BUILD_TYPE=Release > logs/cmake-configure.log 2>&1
  cmake --build llama.cpp/build --config Release -j16 > logs/cmake-build.log 2>&1
fi
"$ROOT/llama.cpp/build/bin/llama-server" --version 2>&1 | tee logs/llama-server-version.txt

# 4. node v22 (npmmirror dist mirror)
if [ ! -x "$ROOT/bin/node/bin/node" ]; then
  curl -fsSL -o /tmp/node22.tar.xz https://npmmirror.com/mirrors/node/v22.21.1/node-v22.21.1-linux-x64.tar.xz
  mkdir -p "$ROOT/bin"
  tar -xJf /tmp/node22.tar.xz -C "$ROOT/bin" --strip-components=1
  rm -f /tmp/node22.tar.xz
fi
"$ROOT/bin/node/bin/node" -v | tee logs/node-version.txt
echo SETUP_OK
