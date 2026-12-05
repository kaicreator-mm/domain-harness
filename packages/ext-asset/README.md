# @kaicreator/dh-ext-asset

Small immutable JSON candidate assets and governed selection. Optional package, independent of Kernel and no runtime registry. Install with the explicit direct dependencies declared in package.json. See [SKILL](./SKILL.md) for interfaces, usage and boundaries. Source repository tests execute real representative uses.

- CandidateAssetElement<T>(trustedDir,rootContract): store(asset), read(ref), adopt(selection,candidateRef,verify,authorize,current), rollback(selection,verify,authorize,current).
- Immutable bounded JSON files and exact fingerprint; ordinary SDK workflow verifies/authorizes current candidate, returns a proposed Selection. Business owns authority, compatibility, persistence and activation; no hot update, CAS, weight storage or global pointer. Trusted host directory only.
- Example: verified price rule correction, authorized adopt and rollback to validated baseline.
