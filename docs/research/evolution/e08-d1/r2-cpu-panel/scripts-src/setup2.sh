#!/usr/bin/env bash
# E08-D1 R2 setup2: llama.cpp v1.1.0 via codeload tarball (git clone died on GitHub HTTP/2 flake)
set -x
set -euo pipefail
ROOT=/home/cc/e08-d1
cd "$ROOT"
mkdir -p logs bin

# 1. pinned source tarball
curl -fSL --retry 3 --retry-delay 5 -o /tmp/llama-v1.1.0.tar.gz \
  "https://codeload.github.com/ggml-org/llama.cpp/tar.gz/refs/tags/v1.1.0" 2> logs/tarball-curl.log
sha256sum /tmp/llama-v1.1.0.tar.gz | tee logs/llamacpp-tarball-sha256.txt
rm -rf llama.cpp
mkdir -p llama.cpp
tar -xzf /tmp/llama-v1.1.0.tar.gz -C llama.cpp --strip-components=1
echo "tag=v1.1.0 annotated_tag=bdda03620c7355b4779afa8f78cb86129e9bf408 commit=171527522610996f5f0acf12334e185156ca8f44 source=codeload tarball (no .git; commit resolved via GitHub API repos/ggml-org/llama.cpp/git/tags/bdda03620c7355b4779afa8f78cb86129e9bf408)" | tee logs/llamacpp-commit.txt

# 2. CPU-only build
if [ ! -x llama.cpp/build/bin/llama-server ]; then
  cmake -S llama.cpp -B llama.cpp/build -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DGGML_HIP=OFF -DGGML_BLAS=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON -DCMAKE_BUILD_TYPE=Release > logs/cmake-configure.log 2>&1
  cmake --build llama.cpp/build --config Release -j16 > logs/cmake-build.log 2>&1
fi
./llama.cpp/build/bin/llama-server --version > logs/llama-server-version.txt 2>&1 || true
cat logs/llama-server-version.txt

# 3. node v22
if [ ! -x "$ROOT/bin/node/bin/node" ]; then
  curl -fsSL -o /tmp/node22.tar.xz https://npmmirror.com/mirrors/node/v22.21.1/node-v22.21.1-linux-x64.tar.xz
  mkdir -p "$ROOT/bin"
  tar -xJf /tmp/node22.tar.xz -C "$ROOT/bin" --strip-components=1
  rm -f /tmp/node22.tar.xz
fi
"$ROOT/bin/node/bin/node" -v | tee logs/node-version.txt
echo SETUP2_OK
