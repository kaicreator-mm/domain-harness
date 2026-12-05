# @kaicreator/dh-ext-evidence

Bounded source-bound value lineage recorder. Optional package, independent of Kernel and no runtime registry. Install with the explicit direct dependencies declared in package.json. See [SKILL](./SKILL.md) for interfaces, usage and boundaries. Source repository tests execute real representative uses.

- SourceEvidenceElement<D>(domain,assetRevision): observe(ObservedValue), finish(outcome,runRef?). One run, at most 32 rows, source/plan/verify stage roles; actual input/output digests and deep comparison of explicitly linked values. Returned report does not mutate recorder.
- Business supplies trusted actual observations, selects authorized fields and performs validation. Hashes are not truth, permissions, anonymity or proof of remote effects. No storage engine or automatic diagnosis.
- Example: record Catalog or Workshop source->plan->verify values; reject mismatched source link.
