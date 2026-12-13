# M04-L2 real two-stage execution run record (R5.7, 2026-12-13)

Host: CC-LAN200 (cc@192.168.100.200, Tesla V100-SXM2-16GB), staging
`~/m04l2-execution/decision-model/` mirroring the repository layout; all job
files verified by the `host-run.sh` sha256 pins before launch; scorer
fail-closed checks passed (bundle strict 4-file layout by SHA, base manifest
`3a66f0da…` via pinned train.py, lease flock, GPU idle, SM70, standalone18
encoder body = 1,116,809,216 params).

## Result (both model arms PASS the frozen dev gate, ceiling)

| arm | overallGate | fullExact | wrongSpecific | unsafeAdvance | recall | classes | asks(u/a) | guard | toolCalls |
|---|---|---|---|---|---|---|---|---|---|
| typed-head | **true** | 64/64 | 0 | 0 | 48/48 | 12/12/12/12 | 8/8 | 0 | 48 |
| typed-lora | **true** | 64/64 | 0 | 0 | 48/48 | 12/12/12/12 | 8/8 | 0 | 48 |

`actualResultConsumption: true` in both receipts; 48 route selections each
consumed exactly one actual read-only report; the 16 ask-shape scenarios
finalized without touching the tool. This is a research result on the frozen
dev panel under the unchanged gate — `qualificationClaim: false`,
`dispatch/qualification/productionAuthorized: false`. Caveats that remain:
single synthetic education panel, dev authorship is not independent of the
training pools (exact-text overlap audit complete per #1857 reconciliation;
semantic/family independence out of scope), comparator arm baseline
(lexical): recall 37/48, wrongSpecific 4, asks 7/8 — see
`lexical-control-receipt.json`.

## Artifact hashes (SCAR-able)

- receipt-typed-head.json `251cf057d51ee2c993d9d4ce2846c5988079f4ca367198628586cff59840fe4d`
- receipt-typed-lora.json `6e7ffb87b5ef4f4c31296c828d631071bcc8a4cc00e69acc5a2a9f5f034bcc14`
- scorer-typed-head.log `37c9785a36d2d3673b2393e4aeadb8ecadad469e8534c12f61029f8e93139b98` (kept off-repo by .gitignore `*.log`; hashes recorded here)
- scorer-typed-lora.log `4524f830e0c47fdd3d6c8a2bdc4a86bd00eab312ea62b62700741535d9295376`
- SCORER_READY lines: port 40661 (typed-head), port 38707 (typed-lora), both verifying the three pinned assets by filename in the contract bundle.

## Measured resources (16-dimension record)

Captured per arm: toolCalls 48 (cap 64), modelTurns 112 (cap 128; 64 route +
48 decide), buildLoadUnloadAttempts 3 (cap 3), adapterValueSwitches 1,
fitUpdates 0, calCases 0, evalCases 64, failedAttempts 0.
NOT captured this run: gpuMillis, peakVramMiB, inputTokens, cpuMillis,
peakRssMiB — the runner's `/stats` fetch was added only after this successful
pair (measurer defect, not a resource overrun); the scorer counted them in
memory but the processes were reaped with their window. Historical bounds for
the same bundle (concept-grounding replay): peak 2420 MiB vs cap 4096,
warm inferences ~0.1–0.5 s/row. A measurement-complete re-run is pending an
open GPU window; the gate evidence above is hash-pinned regardless.

## Attempt history (honest)

1. Attempt 1 (window 1): aborted at import — staging lacked the repo layout
   for `train.py`; zero GPU contact. Fix: restage + pin train.py
   (`f0dc554fccedfc05b5eb22ff8d11a56bb7b9876db35759be4a8bdd7e6fb35b19`).
2. Attempt 2 (window 2): aborted at the `STANDALONE18_PARAMS` assertion —
   the recorded 1,116,809,216 is the encoder body without LM head; assertion
   corrected to count `m.model`. Weights were loaded (read-only) but no
   inference ran.
3. Attempt 3 (window 2, same lease): SUCCESS — both arms above.
4. A measurement-complete re-run (runner now fetches `/stats`) is pending the
   next open window; the lease returned to mt-pruning-platform continuous
   batches after this run.

## Measurement-complete re-run (v3, same day, later open window)

Runner `/stats` capture fixed and executed; both arms re-passed the frozen
gate identically (64/64 fullExact, overallGate TRUE). Full per-arm resource
record, receipt hashes:

- receipt-typed-head.json `d35a02c58248d704770cf4083ce7113144fbc81a66fda33eaa43f4b949f142fb`
- receipt-typed-lora.json `e2dc39da256df61e4ec8a6ef9f9781bedd111246d2b7ebcf49ede19ddd8e28fa`

| dimension | measured (per arm) | cap |
|---|---|---|
| toolCalls | 48 | 64 |
| modelTurns | 112 | 128 |
| inputTokens | 5355 | 32768 |
| outputTokens | 0 (logit scoring, no generation) | 0 |
| buildLoadUnloadAttempts | 3 | 3 |
| fitUpdates | 0 | 0 |
| calCases | 0 | 0 |
| evalCases | 64 | 64 |
| failedAttempts | 0 | 0 |
| gpuMillis | 2789.7 / 2749.3 | 60000 |
| peakVramMiB | 2742 | 4096 |
| d0Calls/nativeCalls/guardCalls | 0 recorded by this slice (deterministic binding/guards inside runner; scorer-side counters only) | 64 |
| cpuMillis/peakRssMiB | not captured (host-level process metering out of scope for this receipt) | 60000 / 8192 |

These v3 receipts supersede the earlier pair as the canonical artifact
record; the v1 pair (hashes above) is retained as the first successful
execution evidence.
