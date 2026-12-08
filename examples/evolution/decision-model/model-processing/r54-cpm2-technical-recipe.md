# MiniCPM5-2B technical recipe — scoped partial A10 publication

STATUS=TECHNICAL_ASSETS_PUBLISHED_A10_REMAINS_OPEN
MODEL=MiniCPM5-2B Q4_K_M; revision 8ad02b786ab81e33d465e1c80562640c55ab2877
BASE_SHA256=ec2d5801640099e97d8d7e8003ad4d81f336e757811f03a26173dddf386602fd
DIRECTORY_SHA256=66e55083fa5b479825c26712d1b2ec777ab07dcc4bd70c65857d186573d6c178
RUNTIME=e18d1b21505423004e48b85403e3c699407e97c1 / SM70 / V100
EVIDENCE_SNAPSHOT=3f2570568c1d44232ba5f3f7bb4afa552aad3c77

## Reusable capability and exact boundary

- E35: actual 43/43 GPU residency, 4K one slot, full model/KV, separate load/unload. Reuse resource/identity validator, not measured capacity for another architecture.
- E37: native template + HTTP/C++ token ID parity + EOG130073, only verified trailing formatting token220 removed, actual 20 positions with 13 train/7 cal. Never transfer token IDs or assume no BOS for new models; E42 shows Gemma native add_special=true.
- E38: independent output.weight rank4 530432 factors, 12 CPU analytic updates using actual frozen hidden/logit capture; native zero exact, fitted logits max prediction error 9.54e-7. Valid only independent output mapping and frozen hidden semantics.
- E39 negative retained: final FFN Down FP32 head approximation fails signal and delta parity, despite exact zero and accurate residual.
- E40: source-derived activation modes on exact actual captures, D4 predicted-hidden rel .00431/cos .999991; no native CUDA dispatch trace. Diagnose actual suffix semantics before training.
- E41: rank4 32768 factors last Dense FFN Down only, D4 forward/identity STE gradient, 8 updates, native delta RMS .0062695, rel .062267, cosine .998063, exact zero/frozen SwiGLU. Init A .01 vs .001 and D4 both changed; not factorial. No full body backprop, no Attention, no stacked adapters.
- Reuse code, contracts and failed evidence, not fitted factors, not model quality. New base/runtime/quant/layout/special token policy or target invalidates dependent parity; exact rehash, native fresh scoped validation. A09/B02 still pending D02 admission; C03 aggregate not closed; no full A10, no product qualification or heldout.

## Exact evidence registry

- [r54-cpm2-a03-terminal.json](https://github.com/kaicreator-mm/domain-harness/blob/3f2570568c1d44232ba5f3f7bb4afa552aad3c77/examples/evolution/decision-model/model-processing/r54-cpm2-a03-terminal.json) — 15adcd6188dc6b264a6f488ccac7a90411ac1bd0 — TECH_PASS
- [r54-a04-a05-terminal.json](https://github.com/kaicreator-mm/domain-harness/blob/3f2570568c1d44232ba5f3f7bb4afa552aad3c77/examples/evolution/decision-model/model-processing/r54-a04-a05-terminal.json) — 0363340707d1827a8d6ae4b4d4b9a793e81d4663 — TECH_PASS
- [r54-head-fit-terminal.json](https://github.com/kaicreator-mm/domain-harness/blob/3f2570568c1d44232ba5f3f7bb4afa552aad3c77/examples/evolution/decision-model/model-processing/r54-head-fit-terminal.json) — d6612a4e038cd381ec685e5615c7dbbf636086ab — TECH_PASS
- [r54-internal-down-d4-terminal.json](https://github.com/kaicreator-mm/domain-harness/blob/3f2570568c1d44232ba5f3f7bb4afa552aad3c77/examples/evolution/decision-model/model-processing/r54-internal-down-d4-terminal.json) — 059742eb20324dbe9a9a5cae27dd02d5dd1e7bdb — TECH_PASS
- [r54-head-delta-diagnostic-receipt.json](https://github.com/kaicreator-mm/domain-harness/blob/3f2570568c1d44232ba5f3f7bb4afa552aad3c77/examples/evolution/decision-model/model-processing/r54-head-delta-diagnostic-receipt.json) — f20f65a384deb85ab06c9f54cee1531501f4cd16 — CAUSAL_QUANTIZATION_REFERENCE_SUPPORTED_SIGNAL_GATE_UNCHANGED
- [r54-internal-down-attempt01.json](https://github.com/kaicreator-mm/domain-harness/blob/3f2570568c1d44232ba5f3f7bb4afa552aad3c77/examples/evolution/decision-model/model-processing/r54-internal-down-attempt01.json) — 9fd11815c080b17e704ba9f253b0ec189843a7db — BLOCKED_ATTEMPT_REVIEW

Controller verified each exact Git blob and parsed status. No new independent validation or actual training in this publication.
