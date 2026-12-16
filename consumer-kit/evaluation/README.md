# Domain evaluation and diagnostics — 0.11.11 R5

This consumer-side helper compares actual domain adapters against a fixed domain-owned reference, not an SDK replacement, authorization mechanism or automatic model adoption system.

## Evaluate a domain

1. Freeze the case manifest before execution: schema dh-domain-evaluation/v1, scope, revision, tier, and fixed case rows with unique id, family, task, input, expected status and exact value or reasonCode, and category. Preserve all cases, including expected non-completions. Reference labels and business guards are domain-owned; do not generate a reference from candidate outputs. Keep development/independent evaluation family separation in the actual domain data contract.
2. Implement baseline and candidate adapters returning {outcome, usage?}; use the existing installed SDK outcome types. Optional usage fields are nativeCalls, modelCalls, declaredWorkUnits. Report only actually observed counters; missing counters have reportedCases=0, not measured zero. Wall time is local evaluator elapsed time including adapter, normalization and verification, not model latency or a performance benchmark.
3. Supply a separate verify(case, normalizedOutcome) callback and an independently verified source identity. evaluate validates the suite, calls both adapters, routes all six native outcomes, retains errors as ADAPTER_ERROR and records matched/verified/pass separately. It returns actual fixed-denominator metrics, completion coverage, status confusion accuracy via the native evaluation Ext, diagnostics and per-case evidence refs. KEEP_BASELINE means both arms meet the exact contract, not that candidate quality is universally inferior. HOLD_BASELINE or HOLD_CANDIDATE requires diagnosis, not weakening the reference.
4. verifyReport checks the case manifest identity, per-row evidence binding, aggregate consistency and recommendation. Hashes bind recorded content; they do not prove authenticity, independent reference quality, source authority or safe effects. Keep actual source, execution and host authorization evidence separately. This tool never authorizes adoption or executes external training.

## Actual external consumer witness

Use the A01 installer to create an independent installed consumer with data, evaluation, knowledge, rule and solver Ext (or the existing full installed profile). Copy this directory to evaluation/ in that consumer. Copy the exact A02 shared sdk-only.mjs, maintenance.mjs and lookup.mjs to src/, and maintenance-config.json to config/maintenance.json. The verifier checks their source hashes.

Run:

```sh
node evaluation/verify.mjs > evaluation-result.json
```

The fixed visible technical suite has 14 cases: 6 quotes, 6 knowledge/rule decisions, 2 resource schedules. Strong domain baseline independently computes exact price, matching knowledge and rules, and exhaustive bounded schedule; candidate uses the actual installed SDK/Ext. Seven COMPLETE, four REJECT, three UNKNOWN (including exhausted solver budget). Both arms pass all 14; expected rejection and UNKNOWN are contract passes but not completed tasks. Two actual solver calls counted; other call/work counters not instrumented. Nine evaluator negative checks include corrupt result or aggregate, omitted row, malformed outcome, invalid usage and wrong values. Injected candidate faults retain all 14 cases and produce 11/14, HOLD_CANDIDATE.

Authority, stale input, hard guard, denied rollback and actual next-run rollback are separate actual A06 lifecycle witness checks, not extra rows added to this denominator. See A06 consumer-kit/evolution/verify.mjs and A07 lifecycle receipt. The helper uses only visible technical cases. Do not call this a held-out quality, generalization, real-business, or LLM development benchmark. Final R5 CI and real project pilots remain A08.
