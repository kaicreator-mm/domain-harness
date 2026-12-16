# ext-knowledge
- Package: @kaicreator/dh-ext-knowledge, Node >=22.12, static root ESM.
- fuseRankings(sources,limit,k?,maxItems?): weighted reciprocal rank fusion, stable tie order, explicit source ranks. Duplicate IDs within one list rejected. Rankings are not facts, confidence, or authorization.
- Example: combine actual lexical rankings and SDK VectorQueryElement results; domain chooses filtering, completeness and evidence.
- Actual representative tests: scripts/tests/ext-expansion.test.mjs in source repository.

- LexicalSearchElement(documents,limits).search(queryTokens,limit): bounded in-memory BM25 with actual document IDs and matched terms; caller chooses tokenization and normalization; combine with existing fuseRankings and SDK vector results.

<!-- DH_R4_COMPONENT_SKILL_INDEX -->
## 组件级 Skill（0.11.11）

[按组件选择使用指南](skills/README.md) · [机器可读索引](skills/index.json)。优先加载任务所需叶文件；不一次加载全部 Skill。每个叶包含真实获取、调用、边界、实际声明、成员和示例来源。
