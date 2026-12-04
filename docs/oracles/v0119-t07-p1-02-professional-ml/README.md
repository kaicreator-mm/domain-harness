# P1-02 independent professional ML reference — sealed before successor execution

Task: #1854 / 7420022749; prior independent review #1854 / 7419568456.
Reference base HEAD 5a012ef4c0dde3864bd4656824939ec5da85c4f3, TREE da3e186de28156197d471eeff15bc21ddb14c2af.
This is a supplemental reference for T04-ML-01 / V2 / E4 only, not a replacement of the original sealed Oracle or a product acceptance. Prior reviewer is independent of implementation, as requested; the next acceptance must distinguish this author role. No new product implementation or training.

## Single business witness

Two repair orders share a workshop repair bay. A host-owned bounded KNN regression estimates repair duration from a single normalized work-unit count, with six synthetic historical measurements and two new queries. This is a small realistic scheduling fixture, not production telemetry or a model generalization benchmark. The held-back synthetic measurement reference is independently fixed before successor execution. Neither the previous [3,2] prediction nor the prior author-defined fixture is reused.

- `inputs.json`: only `modelInput` is sent to the existing CliKnnRegressor/actual sklearn 1.7.2 runner. Other fields are Business scheduling data, not ML features.
- `expected.json`: independent reference, expected KNN result and optimum; never pass expected values, labels, or expected schedule to the adapter/solver. Use the reference only after inference for validation. Predicted durations must populate the corresponding repair tasks, not be replaced by constants.
- `check-reference.py`: standard-library reference recomputation, separately enumerated feasible schedules, optional actual report value check. A feasible alternative optimal schedule is accepted; no tie-breaking requirement. Run `python3 check-reference.py` for self-check and `python3 check-reference.py actual-report.json` after actual execution.

## Actual acceptance predicates (one execution, no additional matrix)

1. Actual existing CliKnnRegressor inside ordinary Workflow: exactly one sklearn inference on the fixed modelInput, version/implementation and actual run/scope recorded; no reference leakage or mocked outputs.
2. Actual result matches the held-back synthetic duration reference, then actual values (ordered a-repair,b-repair) flow to existing WorkshopElement/qualified solver; retain normalized input, result, policy, source identity, producer/consumer occurrence evidence and prediction fingerprint. Ordinary domain Guard/currentness retained. Invalid/unverified inference must not become an approved schedule (inherit prior negative tests; no new negative matrix).
3. Actual business result COMPLETE, all six integer starts feasible for the fixed policy, machine exclusion, precedence, horizon, makespan independently optimal, no effects. No mandatory exact tie schedule. Report existing professional-ML fields plus fixtureId and policy; `prediction.reference` contains source and durations only. The checker checks values/shape, not runtime authenticity: reviewer must read actual source/job, compare source and result lineage to actual calls, verify hashes and confirm no output substitution. Existing qualified adapter, solver, package and runtime proofs inherited where unaffected.

Reference publication is GitHub-pinned; no additional private ACL or production quality claim. The implementation should use inputs from this seal, keep expected data out of inference and solver input, and run once after publication. The independent expected file is for evaluation, not an implementation recipe. No product PASS is issued by this seal; P1-02 remains pending actual execution and acceptance, T07d remains blocked. Other P1 work can proceed independently.
