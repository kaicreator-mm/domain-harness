#!/usr/bin/env bash
# No model, native tool, raw source data, or independent reference access.
set -euo pipefail
test "$(git rev-parse HEAD)" = "${CI_COMMIT_SHA:?exact CI commit required}"
# Shallow clone needs these historical commit/tree objects, not a data checkout.
for rev in 705aea5d96ef61fd07ecab6aab0ed27d66c70846 bd550f049bb36325f840926cfbc8516ece2a7793 410cc2cfc7917d6222b7eef0052dcde710183887; do
  if ! git cat-file -e "$rev^{commit}" 2>/dev/null; then
    git fetch --no-tags --filter=blob:none --depth=1 origin "$rev"
    git cat-file -e "$rev^{commit}"
  fi
done
p=examples/evolution/decision-model/r56-design
node "$p/preuse-guard.test.mjs"
node "$p/preparation-entry.test.mjs"
node "$p/activation.test.mjs"
tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT
 git show 705aea5d96ef61fd07ecab6aab0ed27d66c70846:docs/product/DomainHarness_v0.11.10_TASK_DAG.json > "$tmp"
node examples/evolution/decision-model/r55-design/research-consumer.test.mjs "$tmp"
node examples/evolution/decision-model/r57-design/activation.test.mjs
