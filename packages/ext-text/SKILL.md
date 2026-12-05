# ext-text
- Package: @kaicreator/dh-ext-text, Node >=22.12, static root ESM.
- normalizeText(text,maxBytes?): NFC and CRLF/CR normalization, no language-specific folding.
- chunkText(text,maxGraphemes,overlap?,maxBytes?,maxChunks?): original UTF-16 offsets, grapheme boundaries, bounded input/chunks/aggregate output, not words or model tokens.
- Example: chunk multilingual document text before embeddings, retain offsets for evidence.
- Actual representative tests: scripts/tests/ext-expansion.test.mjs in source repository.

- textSimilarity(left,right,maxCells?): NFC grapheme edit distance and normalized score; no semantic equivalence, language folding or transliteration.
