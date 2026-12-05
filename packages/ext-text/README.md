# @kaicreator/dh-ext-text

Bounded Unicode text normalization and grapheme chunking. Optional package, independent of Kernel and no runtime registry. Install with the explicit direct dependencies declared in package.json. See [SKILL](./SKILL.md) for interfaces, usage and boundaries. Source repository tests execute real representative uses.

- normalizeText(text,maxBytes?): NFC and CRLF/CR normalization, no language-specific folding.
- chunkText(text,maxGraphemes,overlap?,maxBytes?,maxChunks?): original UTF-16 offsets, grapheme boundaries, bounded input/chunks/aggregate output, not words or model tokens.
- Example: chunk multilingual document text before embeddings, retain offsets for evidence.

- textSimilarity(left,right,maxCells?): NFC grapheme edit distance and normalized score; no semantic equivalence, language folding or transliteration.
