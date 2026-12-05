# ext-evidence
- Package: @kaicreator/dh-ext-evidence, Node >=22.12, static root ESM.
- SourceEvidenceElement<D>(domain,assetRevision): observe(ObservedValue), finish(outcome,runRef?). One run, at most 32 rows, source/plan/verify stage roles; actual input/output digests and deep comparison of explicitly linked values. Returned report does not mutate recorder.
- Business supplies trusted actual observations, selects authorized fields and performs validation. Hashes are not truth, permissions, anonymity or proof of remote effects. No storage engine or automatic diagnosis.
- Example: record Catalog or Workshop source->plan->verify values; reject mismatched source link.
- Actual representative tests: scripts/tests/ext-expansion.test.mjs in source repository.
