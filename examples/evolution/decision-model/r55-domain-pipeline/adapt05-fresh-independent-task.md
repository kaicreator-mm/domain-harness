OUTPUT_LABEL=DH_V01110_R5_5_ADAPT05_ATOMIC_FRESH_EVAL_INDEPENDENT_SEAL
ROLE=INDEPENDENT_NON_IMPLEMENTER
TASK_ISSUE=#1857

Complete actual source-only semantic reference for the new ADAPT05 panel: 12 causal groups,48 bilingual expressions,480 claims,1850 span positions. Verify the ZIP and inner file hashes. Read only the source pack, not ADAPT05 training outputs, prior references, model performance, formal Dev/heldout, or adapter results.

For each source row classify every ordered span against each of ten ordered claims, S=SUPPORT, O=OPPOSE, I=IRRELEVANT, U=UNCERTAIN. Use full question and structured task to establish scope, distinguish current instruction from obsolete history, specific role from companion role, genuine obligation from caution, explicit absence from missing evidence, and read-only feasibility from purchase authority. Do not invent obligations or fill uncertainty labels merely because a group has an uncertainty mechanism. A span may genuinely contain competing claims; use U for ambiguity/mixed evidence at that span, and preserve distinct S/O across spans for downstream aggregation. No native action or model inference.

Return evaluation-reference.json with rows [{id,taskDigest,spanIds,claimKeys,vectors,disposition,reason}]. vectors: one ten-character string per source span, exact claim order; disposition ACCEPT_SOURCE or HOLD; HOLD requires reason. Preserve every source row. Check whole group/bilingual consistency and report semantic discrepancies or ambiguity; explicitly identify uncertainty/conflict coverage, no fabricated U labels. Include a separate manifest with bytes/SHA256 for the returned reference and coverage counts. The source panel is newly authored after train-only technical fit and before new evaluation inference, intentionally overlaps role/scope parent mechanisms and includes uncertainty boundary cases; this is not independent cross-mechanism generalization or formal heldout certification.

Upload actual reference and manifest to specified return folder and write scoped verdict to #1857. No training or model qualification. Do not repeat historical architecture review.
