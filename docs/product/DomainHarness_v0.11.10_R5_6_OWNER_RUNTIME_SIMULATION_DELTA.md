# R5.6 Owner adjustment: runtime DM2 / generative DM3 / simulation task completion

Owner direction (2026-12-12): “模拟通过视为任务通过；DM2 不负责生成，主要负责运行时处理；DM3 负责生成”。

## Effective execution direction

This is an explicit Owner scope/acceptance change, not an independent reviewer verdict. It supersedes conflicting research-task requirements for real-business evidence and DM2 open-ended generation, within v0.11.10 research. Do not introduce another DAG, repeated routine review, or a new version solely for this change. The canonical DAG blob 4c7fd0b9ff85d3c67fc6b9879b51e76aa1ef3b1f and its scheduler pins remain historical/current machine identity until a coordinated affected-source reconciliation; do not silently mutate a pinned source.

- DM0: deterministic authoritative workflow, rules, state, calculation, tool invocation, typed binding, validation and permissions.
- DM1: structured residual decision models; unchanged.
- DM2: primary runtime semantic/domain processing: understanding, classification, extraction, ranking, contextual reasoning, workflow/tool selection, actual tool-result consumption, typed decision output, uncertainty/ASK and routing. A feature encoder, classifier, ranker, or other non-generative model is eligible. No mandatory LM generation head, free-form text generation, causal generation training, or token-generation quality gate. Typed decisions/proposals are not open-ended content generation. DM0 retains execution authority.
- DM3: open-ended content/artifact, knowledge and training-data generation, complex reasoning when needed, teacher/evolution/diagnosis and fallback. Invoke only when needed and authorized; no new provider credentials, spending, external data transfer or production permission inferred from this adjustment.

## Completion contract

Actual execution in a representative simulator with the declared task contract and acceptance checks satisfied counts as task PASS, not merely preparation or a provisional result awaiting real business. Use synthetic data, modeled tool state and actual workflow execution against the simulator; require actual model fit/reload/inference where applicable, native baseline, family-separated data, observable result verification and evidence. A simulation-backed pass releases the corresponding research dependency just as a real-data-backed pass does. No real-business witness or separate-person review is an additional research completion gate. No silent post-hoc threshold changes, invented execution, test leakage, or reclassification of a failed capability as PASS. A completed comparison with negative results can close a research investigation when its declared deliverable is the comparison/negative disposition, not a capability qualification. Keep historical negative evidence and exact source/asset identities. Actual production authorization, rights, safety and release are separate; no claim of live deployment from a simulated pass. Existing tool refusals/holds remain unchanged; no retry or circumvention.

## Affected canonical crosswalk

- M04-L2: replace generation-centric evaluation with residual semantic decisions, runtime/tool-result consumption and actual simulator workflow correctness; accept simulated tool state when executed through the applicable real workflow/binding/validation path, not canned scores or classification alone.
- LR04B: actual targeted adaptation, reload, matched evaluation and runtime decision usefulness; simulation PASS is valid. Preserve negative scope outcomes; no requirement to train a generative head.
- LR05: reproducible non-generative runtime model construction, architecture/representation/adapter choices, resource and workflow use boundaries. Include negative/no-model options.
- M05-L: freeze exact candidate, runtime representation, schema/route/contract and actual load/resource evidence; no mandatory generation capability.
- M04-QL: frozen candidate plus separate held-out simulated runtime/workflow evaluation satisfying applicable task checks; no real-business witness or separate author required for research pass. Preserve split independence, identity, applicable language/retention and actual native route. Do not claim independent production qualification.
- M06-L, M04-C/X/T, M07: simulated actual consumption/route/integration/feedback/rollback can satisfy corresponding research deliverables when required checks are executed. Do not pretend production adoption, and do not close unexecuted integration or CI checks.
- ER02/ER03D/I/ER04T/D/F/ER05/ER06Q/V: move open-ended runtime generation capability and its evaluation to DM3; retain existing teacher/evolution/fallback responsibilities. Simulation may qualify the research task; if the task specifically claims a concrete provider/model was invoked, actual invocation or exact applicable prior evidence is still needed. No unauthorized service call.
- DM1 research completion uses the same simulation acceptance rule; no expansion into natural-language or generation roles.

## Existing evidence disposition

#1857/7653524285 records actual 280 fit/28 calibration/168 diagnostic rows, 4 ridge fits, 42 optimizer updates (21 LoRA), frozen 18-layer domain-specific combined pooling 165/168 and adapter 166/168 on the author-synthetic diagnostic; Workshop/Education roles are bounded atomic information intent. The 1.1168B standalone encoder was actually exported and reloaded in a new instance (same process), token/feature/logit parity on 16 technical inputs, 2,243,779,473 bytes, 2138.734 MiB allocated after reload. Source HEAD eb7cc5491757e35d979e99b562d4bd10a7ce2ce9, manifest SHA 496a016b96ae9ae920d4fee4fae2fa22c45b4a99ac178fb04e794f4b0a86ea1e.

Record the actual atomic-intent research experiment and technical export/reload as completed research subtasks; non-generative architecture is eligible, not a defect. Do not infer a missing predeclared quality threshold, actual simulator workflow execution, full LR04B/M04-L2 aggregate closure, M05-L complete candidate identity, or later integration from these atomic/technical receipts alone. Reconcile the formal DAG by mapping existing receipts to revised node contracts, credit every actual simulation pass once and close newly satisfied nodes in dependency order; do not repeat completed experiments for administrative reasons. Existing canonical count 44/68 (DM2 10/17) is the pre-reconciliation machine snapshot, not the new research completion target.

## Execution priority

Batch actual runtime model evaluation and simulator workflow integration. Reuse the 18-layer encoder rather than forcing generation or extra training. Focus on tool selection, typed binding, result consumption and next-step decisions in normal workflows. If the lightweight candidate fails, compare targeted training or deterministic alternatives. Transfer open-ended generation work to DM3 as a separate role stream. Preserve exact receipts and failures.
