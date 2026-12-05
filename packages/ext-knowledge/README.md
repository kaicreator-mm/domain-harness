# @kaicreator/dh-ext-knowledge

Bounded reciprocal rank fusion for independent retrieval results. Optional package, independent of Kernel and no runtime registry. Install with the explicit direct dependencies declared in package.json. See [SKILL](./SKILL.md) for interfaces, usage and boundaries. Source repository tests execute real representative uses.

- fuseRankings(sources,limit,k?,maxItems?): weighted reciprocal rank fusion, stable tie order, explicit source ranks. Duplicate IDs within one list rejected. Rankings are not facts, confidence, or authorization.
- Example: combine actual lexical rankings and SDK VectorQueryElement results; domain chooses filtering, completeness and evidence.

- LexicalSearchElement(documents,limits).search(queryTokens,limit): bounded in-memory BM25 with actual document IDs and matched terms; caller chooses tokenization and normalization; combine with existing fuseRankings and SDK vector results.
