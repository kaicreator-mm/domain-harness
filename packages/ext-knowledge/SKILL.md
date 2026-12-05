# ext-knowledge
- Package: @kaicreator/dh-ext-knowledge, Node >=22.12, static root ESM.
- fuseRankings(sources,limit,k?,maxItems?): weighted reciprocal rank fusion, stable tie order, explicit source ranks. Duplicate IDs within one list rejected. Rankings are not facts, confidence, or authorization.
- Example: combine actual lexical rankings and SDK VectorQueryElement results; domain chooses filtering, completeness and evidence.
- Actual representative tests: scripts/tests/ext-expansion.test.mjs in source repository.

- LexicalSearchElement(documents,limits).search(queryTokens,limit): bounded in-memory BM25 with actual document IDs and matched terms; caller chooses tokenization and normalization; combine with existing fuseRankings and SDK vector results.
