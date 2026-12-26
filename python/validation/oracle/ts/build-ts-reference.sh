#!/usr/bin/env bash
# Reproducible clean build of the fixed TS reference (PROTOCOL.md §7).
# Usage: bash ts/build-ts-reference.sh <repo> <sha> <outdir>
#   1. git archive <sha> into an empty <outdir>
#   2. npm ci --no-audit --no-fund
#   3. build packages/domain-harness via its fixed scripts (xstate bundle, catalog --check, clean, tsc, --pack)
#   4. prove package-lock.json is byte-identical to the commit via `git show <sha>:package-lock.json | cmp`
#   5. print TS_REFERENCE_READY sha=<sha> node=<process.version>
set -euo pipefail

if [ "$#" -ne 3 ]; then
  echo "usage: bash build-ts-reference.sh <repo> <sha> <outdir>" >&2
  exit 2
fi

REPO="$1"
SHA="$2"
OUTDIR="$3"

if [[ ! "$SHA" =~ ^[0-9a-f]{40}$ ]]; then
  echo "error: <sha> must be a 40-character lowercase hex commit id: $SHA" >&2
  exit 2
fi

REPO="$(cd "$REPO" && pwd)"
git -C "$REPO" rev-parse --verify --quiet "${SHA}^{commit}" >/dev/null

if [ -e "$OUTDIR" ] && [ -n "$(ls -A "$OUTDIR" 2>/dev/null)" ]; then
  echo "error: outdir exists and is not empty (refusing to mix stale artifacts): $OUTDIR" >&2
  exit 1
fi
mkdir -p "$OUTDIR"
OUTDIR="$(cd "$OUTDIR" && pwd)"

git -C "$REPO" archive --format=tar "$SHA" | tar -x -C "$OUTDIR"

(
  cd "$OUTDIR"
  npm ci --no-audit --no-fund
)

(
  cd "$OUTDIR/packages/domain-harness"
  node ../../scripts/prepare-sdk-bundled-xstate.mjs \
    && node ../../scripts/sdk-capability-catalog.mjs --check \
    && node ../../scripts/clean-sdk-dist.mjs \
    && npx tsc -p tsconfig.build.json \
    && node ../../scripts/sdk-capability-catalog.mjs --pack
)

git -C "$REPO" show "${SHA}:package-lock.json" | cmp - "$OUTDIR/package-lock.json"

NODE_VERSION="$(node -p 'process.version')"
PLATFORM="$(node -p 'process.platform')"
ARCH="$(node -p 'process.arch')"
printf '{"sha":"%s","node":"%s","platform":"%s","arch":"%s"}\n' \
  "$SHA" "$NODE_VERSION" "$PLATFORM" "$ARCH" > "$OUTDIR/ts-reference-build.json"

echo "TS_REFERENCE_READY sha=${SHA} node=${NODE_VERSION}"
