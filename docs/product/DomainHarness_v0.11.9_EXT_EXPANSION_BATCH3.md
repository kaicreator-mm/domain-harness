# Ext active expansion · batch 3

Base 3c472cec4910740d27d0c4dc81459338fa7bb8f7. CI3472 failed at two preserve-caught-error lint errors in Ext Media; actual fix retains cause without changing no-overwrite semantics. No SDK/Kernel source changes. No new npm runtime dependencies.

- Ext Data: finite numeric summary, grouped aggregate and explicit flat record validation (no coercion, no full JSON Schema engine).
- Ext Knowledge: bounded in-memory BM25 with caller-supplied tokens and source IDs; composes with actual archived embeddings and reciprocal-rank fusion. Not truth/confidence or automatic language segmentation.
- Ext Solver: stable dependency topology/layers/earliest starts/critical path, rejects cycles and foreign edges; dependency-only makespan lower bound, resource constraints handled by existing solver. Actual workshop case: dependency-only makespan 8, resource-constrained makespan 10.
- Ext Model: bounded exact vector similarity ranking, reusable EmbeddingRankElement calls EmbeddingElement once in a batch; actual provider call returned expected repair/inventory order, 23 input tokens. Not cross-encoder reranking or general model accuracy.
- Existing 12 Ext packages now expose 32 runtime symbols. Static catalog generated and checked. Integrated consumer explicitly records passed/skipped counts, not only success.

Actual staged strict build and affected lint PASS. Linux native Node22.12.0 19/19, exact 13 package sets dist bytes and lock integrities match. Windows native Node22.12.0 18 PASS / 1 SKIP (PDF optional pypdf not configured). Actual installed rank provider call separately archived at scripts/tests/fixtures/ext-embedding-rank-actual.json SHA256 dab36c9511e74466ab713ec6d0bb5c5619ef33e7582e224d6577c464f634bb83. See docs/engineering/DomainHarness_EXT_EXPANSION_BATCH3_RECEIPT.json for identities and jobs. Full integrated exact CI pending; not release archive or final independent acceptance. No training/publish/tag/merge.
