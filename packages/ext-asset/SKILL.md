# ext-asset
- Package: @kaicreator/dh-ext-asset, Node >=22.12, static root ESM.
- CandidateAssetElement<T>(trustedDir,rootContract): store(asset), read(ref), adopt(selection,candidateRef,verify,authorize,current), rollback(selection,verify,authorize,current).
- Immutable bounded JSON files and exact fingerprint; ordinary SDK workflow verifies/authorizes current candidate, returns a proposed Selection. Business owns authority, compatibility, persistence and activation; no hot update, CAS, weight storage or global pointer. Trusted host directory only.
- Example: verified price rule correction, authorized adopt and rollback to validated baseline.
- Actual representative tests: scripts/tests/ext-expansion.test.mjs in source repository.

<!-- DH_R4_COMPONENT_SKILL_INDEX -->
## 组件级 Skill（0.11.11）

[按组件选择使用指南](skills/README.md) · [机器可读索引](skills/index.json)。优先加载任务所需叶文件；不一次加载全部 Skill。每个叶包含真实获取、调用、边界、实际声明、成员和示例来源。
