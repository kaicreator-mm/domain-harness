# ext-asset
- Package: @kaicreator/dh-ext-asset, Node >=22.12, static root ESM.
- CandidateAssetElement<T>(trustedDir,rootContract): store(asset), read(ref), adopt(selection,candidateRef,verify,authorize,current), rollback(selection,verify,authorize,current).
- Immutable bounded JSON files and exact fingerprint; ordinary SDK workflow verifies/authorizes current candidate, returns a proposed Selection. Business owns authority, compatibility, persistence and activation; no hot update, CAS, weight storage or global pointer. Trusted host directory only.
- Example: verified price rule correction, authorized adopt and rollback to validated baseline.
- Actual representative tests: scripts/tests/ext-expansion.test.mjs in source repository.
