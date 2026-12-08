# E64 — compose raw model boundary with TM01 guards

Scope: C01/C02/D03, CPU-only. Parent 7b043c2ca55a32460a6765b1d78c6a4e5642b6ac; claim #1857/7519298416. Reuse E63 raw request/response and existing D03/TM01 orchestration, not a second workflow engine.

- Proposal parse acceptance, native binding acceptance, observation, draft parse acceptance and semantic screening are separate evidence stages. A JSON object with a foreign binding is still rejected before a host call. ASK invokes no host.
- Raw or transport failure in the draft stage must retain the previously consumed host receipt IDs, cost, events and original captured raw output when present. Do not fabricate a capture for a missing/malformed envelope, repair model output, retry automatically, or mark a rejected draft publishable.
- Re-derive the label-free proposal projection from the pinned case and validate manifest/case identities before calls. Keep immutable request digests and stage status; a syntactically valid substituted projection is not equivalent evidence.
- Synthetic host receipts used for software integration do not become actual SDK runs. Mark composition as INJECTED_FIXTURE_ONLY; refuse those rows in actual-host aggregation. This is a scoped guard, not general external receipt-authenticity proof.
- Actual CPU tests: initial 16/16 (9 new + 7 inherited), final 19/19 (12 new + 7 inherited), exact 9 original blobs checked, exact 3 changed code blobs printed. Final Gateway job job_01M9AZC0JF004BZ246DNK3PWM8, exit 0; Node24.21.0, temporary aliyun-sg staging removed by trap. E62 historical raw replay retains two accepts and one fenced reject; not new inference.
- Real NativeSession dispatch and actual SDK integration remain pending. Host/wall-budget errors may still abort; actual transport deadlines and evidence durability require further verification. No new GPU, fit, domain residual/reference, heldout, qualification, release, or canonical-node promotion. Original 44/68 unchanged.

Next: connect actual stage-specific NativeSession transport only under a current bounded admission; establish source-linked genuine residual/reference, compare actual native and model paths, and fit only an observed causal gap. Do not repeat neutral calls.
