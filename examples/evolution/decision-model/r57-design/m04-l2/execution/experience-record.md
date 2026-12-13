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

> **Superseded 2026-12-13** by the owner five-point reconciliation and the
> round below: the ledger item is no longer a global blocker and the M04-QL
> panel is downstream, not an M04-L2 prerequisite. List kept for history.

## Update — local admission reconciliation round (R5.7, 2026-12-13)

Dispatch `DH_V01110_R5_7_M04_L2_LOCAL_ADMISSION_RECOVERY`, verified on base
`c33d8f8b` (19/19 interface+scorer tests re-confirmed green before any edit).
See `admission-reconciliation.json` for the full receipt.

What actually changed:

1. `model-backend.mjs` admission message and header comment now state the
   post-reconciliation basis: owner-authorized receipt binding (i) the
   legitimate platform review/permission outcome for the refused operation
   class (or an owner-directed bounded incomplete disposition) and (ii) a
   validated permitted execution path. Fail-closed behavior is byte-identical
   — `MODEL_BACKEND_NOT_ADMITTED` still throws for every non-mock spec
   including self-asserted receipts, and both interface-test message anchors
   ("must not be retried or bypassed", "16-dimension") still hold, so 19/19
   stays green without touching the tests.
2. `admission-reconciliation.json` records the item-by-item disposition of
   `scope-proposal.missingAdmission` and the formal recovery basis for the
   platform refusal. `scope-proposal.json` and `blocker-classification.json`
   are deliberately untouched as historical evidence — the receipt carries
   the deltas instead of rewriting frozen artifacts.

Method card (candidate for a future synthesis round):

6. **Admission contracts must track owner reconciliations, or fail-closed
   messages misstate the gate.** After #1847/7659578230 removed the
   compulsory ledger reconstruction, the backend's error text still demanded
   "the exact 16-dimension cumulative spent/cap ledger" — a requirement that
   no longer exists. A future legitimate admission would have bounced against
   a stale precondition. The fix is text-only at the same boundary: keep the
   throw, the code, and the test anchors; update the stated reason; record
   the delta in an append-only receipt instead of editing frozen proposals.
   Distinguish global blockers (reconciled away) from operation-specific
   restrictions (retained: the refusal itself, per-operation measurements,
   the fail-closed boundary).

Remaining state after this round:

- The one remaining hard blocker is unchanged: the platform security refusal
  on the two-stage execution attempt. Only two legitimate resolution paths
  exist (platform review/permission, or owner-directed bounded incomplete
  disposition retaining NOT_PASS/NOT_RUN). Nothing else gates real
  pinned-bundle execution on top of it.
- 19/19 tests green, mock quality result FAIL (interface only), gates,
  isolation, and permissions unchanged.

## Update — real pinned-bundle execution round (R5.7, 2026-12-13)

Owner admitted the direct V100 execution (session reply 授权); the full
sequence ran end-to-end and both model arms PASS the frozen gate at ceiling
(64/64 fullExact each; see `real/RUN_RECORD.md`). Method cards from this
round:

7. **Authorization binds a file identity, not caller claims.** The owner
   receipt lives on disk and its sha256 is pinned inside the factory;
   caller-supplied receipt objects are never consulted, so "self-asserted
   authorization" is structurally impossible, and editing the receipt file
   re-closes admission. The fail-closed boundary got WEAKER for the admitted
   path and UNCHANGED for everything else.
8. **A shared-GPU lease releases on the lock, not on memory.** Instantaneous
   `nvidia-smi` used-memory dipped below the idle threshold between another
   project's training phases while its lease lock was still held; a memory-
   based poller declared a false window. The authoritative signal is the
   flock probe (try LOCK_EX|LOCK_NB on the lease lock) — and the scorer's
   own flock check would have rejected the false window anyway. Defense in
   depth caught what the poller missed.
9. **Stage the dependency closure, pin every imported helper.** The first
   window was burned by a missing `train.py` (import-time abort, zero GPU
   contact); the second by a mis-calibrated param assertion (recorded
   1,116,809,216 is the encoder body without LM head). Abort-at-boundary is
   the design working: each failure cost seconds, produced a precise code,
   and fixed nothing silently.
