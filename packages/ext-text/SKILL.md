# ext-text
- Package: @kaicreator/dh-ext-text, Node >=22.12, static root ESM.
- normalizeText(text,maxBytes?): NFC and CRLF/CR normalization, no language-specific folding.
- chunkText(text,maxGraphemes,overlap?,maxBytes?,maxChunks?): original UTF-16 offsets, grapheme boundaries, bounded input/chunks/aggregate output, not words or model tokens.
- Example: chunk multilingual document text before embeddings, retain offsets for evidence.
- Actual representative tests: scripts/tests/ext-expansion.test.mjs in source repository.

- textSimilarity(left,right,maxCells?): NFC grapheme edit distance and normalized score; no semantic equivalence, language folding or transliteration.

<!-- DH_R4_COMPONENT_SKILL_INDEX -->
## 组件级 Skill（0.11.11）

[按组件选择使用指南](skills/README.md) · [机器可读索引](skills/index.json)。优先加载任务所需叶文件；不一次加载全部 Skill。每个叶包含真实获取、调用、边界、实际声明、成员和示例来源。
