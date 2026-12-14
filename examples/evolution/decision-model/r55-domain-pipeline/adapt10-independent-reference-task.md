OUTPUT_LABEL=DH_V01110_R5_5_ADAPT10_INDEPENDENT_SOURCE_REFERENCE_SEAL
ROLE=INDEPENDENT_NON_IMPLEMENTER
Read only the supplied ZIP, not GitHub, previous chats, training references, weights, predictions, or any other data. This is actual independent source annotation, not a design review. Verify source.json byte SHA256 using manifest.json. Preserve all 36 source rows, 216 coordinates, and 12 groups.

Each coordinate contains a designated claim, full task context and evidence span. For every coordinate separately:
- proposition: MATCH if the span addresses the same type of obligation (affirmation or denial both count); OTHER if clearly another proposition; UNKNOWN if the proposition itself cannot be determined. Distinguish a question about the obligation from evidence that settles it.
- binding: only for MATCH, RELATED if the span clearly concerns the designated entity, UNRELATED if clearly not that entity, UNKNOWN if unresolved. For OTHER/UNKNOWN proposition, binding must be null. A span may concern both entities; do not force one choice.
- relevance: for MATCH use binding; OTHER -> UNRELATED; UNKNOWN -> UNKNOWN. This is relevance, not agreement/polarity or authorization. Conflicting affirmation/denial of the same proposition for the same named entity is still RELATED; explicit question about the proposition and entity can be RELATED even if its truth is unknown. Do not manufacture uncertainty, authority or extra obligations.
- reason: concise source-grounded explanation. Use the full text for alias/order/identity mapping; do not assume mapping absent from the source.

Return reference.json: {"split":"<source split>","sourceSHA256":"<exact SHA256 of source.json>","rows":[{"sourceId":"...","sourceDigest":"...","coordinates":[{"id":"...","proposition":"MATCH|OTHER|UNKNOWN","binding":"RELATED|UNRELATED|UNKNOWN|null","relevance":"RELATED|UNRELATED|UNKNOWN","reason":"..."}],"disposition":"ACCEPT_SOURCE|HOLD","reason":"..."}]}.
Use JSON null, not string "null". All six coordinates per source, in supplied order. HOLD for materially unresolvable source defect, not ordinary semantic uncertainty. Return manifest.json with reference bytes and SHA256, counts by class/factor, group/source coverage, HOLD list and scoped verdict ACCEPT_SCOPED_SOURCE_ONLY or HOLD. No model calls, training, predictions or product qualification.
