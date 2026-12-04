# Source evidence — actual read-only Catalog and Workshop composition

Run from monorepo root after SDK build: `npm run test:ext`.

The native Catalog replace path and Workshop use their existing business execution,
including actual source/plan/verification boundaries, with opt-in Business observers.
The observer copies authorized read-only values, actual run and scope IDs, implementation
and revision, terminal outcomes and validation. Catalog scope IDs are checked against
its actual SDK execution flow. A lineage edge requires an explicit producer binding
from the business code and equality of observed output/input values, not ancestry or
a digest alone. The source-missing ASK cases record no successful plan/validation.
No effect authorization, raw LLM messages, credentials or arbitrary user payloads are captured.

This is a scoped positive native and early ASK witness, not a full T05 seal:
model/tool continuation, all source authority and currentness cases, complete asset
pins, feedback/Memory reuse and independent Evolution qualification remain separate.
The legacy SDK-only consumer still has no Ext dependency.

For an explicit immutable evidence file set `DH_SOURCE_EVIDENCE_OUT` to a new path. The file is written exclusively, then read back and hashed. The included read-only demo data are not real customer data; other domains must approve value projection and retention before using the observer.
