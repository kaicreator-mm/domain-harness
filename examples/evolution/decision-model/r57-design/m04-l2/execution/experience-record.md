# M04-L2 local blocker recovery — experience record (R5.7, mock-first interface slice)

Scope: local engineering only; zero inference, zero training, zero dispatch. The
intercepted remote operation is not retried or bypassed (see
`blocker-classification.json` for the verbatim record and four-way classification).

## What this slice adds

The frozen execution implementation gap in `scope-proposal.missingAdmission[2]`
is now filled for its engineering half: a two-stage runner (route -> parameterized
read-only report retrieval -> structured result consumption -> typed decision),
its evaluator against the frozen dev gate, and 11 stdlib interface tests. The
model side is a documented constant-policy mock; the pinned-bundle backend
(typed_head `1c2ed325…`, typed_lora `e7c3b2c9…`, evidence_lora `4bf2e741…`) is
fail-closed at the factory and covered by a dedicated test. The 64 scenarios and
96 records are reused verbatim; frozen pins re-verified byte-identical after
every pass.

## Method cards (candidate entries for a future synthesis round)

1. **SDK-faithful mock beats re-implementation.** `node:sqlite` (stdlib, Node 24)
   lets the simulated tool use the same engine as
   `SQLiteDatabaseElement.select`, including its exclusive LIMIT semantics
   (reaching the cap throws `LIMIT`) and read-only connection mode. Port the
   contract, not an approximation: first draft checked the cap before pushing a
   row and silently returned `limit` rows — the SDK throws.
2. **Structured hand-off must be unwrapped once, at one seam.** The backend
   returns `{decision}` objects; the orchestrator validates `.decision`. Passing
   the envelope into a scalar validator surfaced only at e2e — validate the
   layer you own, at the boundary where the shape changes.
3. **Frozen evidence classes and route-ask metrics are disjoint scorers.**
   `evidenceDecisionCounts [12,12,12,12]` holds over the 48 known-target
   scenarios only; the 8 unresolved-ask and 8 absent-ask scenarios are scored by
   `minUnresolvedAsk`/`minAbsentAsk`. Counting ask scenarios into class 2
   (28 total) silently weakens `minPerEvidenceClassCorrect` from >=10/12 to
   >=10/28.
4. **Mock receipts must be self-labeling.** Every receipt from this slice
   carries `status: MOCK_INTERFACE_TEST_NOT_MODEL_QUALITY`, `mock: true`,
   `dispatch/qualification/productionAuthorized: false`, and the evaluator
   asserts the mock does NOT pass the gate. A stub that accidentally scores
   green would counterfeit a quality claim.
5. **Fail-closed real path as a tested artifact.** The admission boundary is not
   documentation: `createModelBackend({kind:'pinned-bundle'})` throws
   `MODEL_BACKEND_NOT_ADMITTED` (message names the 16-dimension ledger and the
   successor-path admission and the no-retry directive), and a test pins that
   behavior against self-asserted receipts.

## Residual blockers (unchanged by this slice)

- OpenAI-environment interception: clearing requires a new owner-authorized
  receipt in that environment; no retry/bypass.
- 16-dimension cumulative spent/cap ledger: still unknown; unknowns were not
  zero-filled (see prior round `../blocker-recovery.json`).
- Validated successor operation path and M04-QL separate unseen panel: open.
- Real-model execution of this runner: blocked until the above admission
  receipt exists; the runner is ready to bind a real backend behind
  `createModelBackend` once admitted.
