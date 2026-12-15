# ME02Q temporal model Elements

Four recovered assets: two GRU, two TCN. Rebuild Ext and use the model-only ME00 workspace: `node smoke.mjs temporal <model-only-root> <compiled-ext-index.js> <output.json>`. Original exact output parity and prefix masking, max 64 observations, malformed input and identity/work checks. Per-model digests use Python sorted compact JSON. No protected references or training data needed. Risk is a model estimate, not authoritative fact.
