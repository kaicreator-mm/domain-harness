# AC03 — Actual feedback-driven domain evolution

Run after building the workspace packages:

    node examples/evolution/v01111/dm1/adaptive/evolution/verify.mjs

This reference consumer reuses AC00/AC01 contracts and native execution, the exact AC02 candidate registry and actual fit receipts, and the unchanged R1 shared EvolutionLifecycle. It uses only already-exposed AC02 discovery, fit, calibration and evaluation groups. The AC04 reserved future groups are not generated or read.

FeedbackJournal verifies exact input, facts, manifest, plan, observed output and host observation digest; duplicate identical terminal observations return the same receipt and conflicting duplicates fail closed. The journal is an in-memory reference host adapter, not a new durable runtime. proposeEvolution returns an advisory KEEP, DERIVE, RETRAIN, SWITCH, COMPOSE, DM0 or ABSTAIN from actual verified feedback, calibrated whole-route selection and resource eligibility. No automatic authorization or training from an unverified label. Training proposals require an admitted recipe; selection and staging are separate from authorization. AC02 cache reuse validates exact data/recipe/trainer and artifact hashes without refitting.

The actual repair is the interaction-feature Logistic replacing an erroneous historical Linear route. The actual growth is a temporal CART route that fits a 4000 declared-work-unit plan while the historical GRU's minimum runtime work reservation makes its plan ineligible. Both have scoped gains over their incumbent on the already-exposed development groups; the strong deterministic DM0 remains preferable when available. These are explicit native declared resource units (not measured compute or latency). The example does not promote a composite route without comparative benefit; COMPOSE remains an advisory action for a selected calibrated composition.

The unchanged R1 lifecycle stages isolated immutable assets, verifies candidate lineage, denies bad/stale/unapproved selection, preserves an in-flight old selection during an authorized next-run switch, consumes actual new native runs, records immutable feedback and rejects wrong versions/denied rollback. Rollback and a fresh old-model consume verify the original output. Host callbacks are trusted; isolated temporary directories are removed. There is no durable global active pointer, production qualification, external business action or automatic adoption. AC04 will evaluate future groups and the wider domains independently of this selection.
