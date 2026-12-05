# 0.11.9 · Workflow 公共语义与 Ext 职责复核
Owner #1619/7432244458; previous integrated baseline b65915c609eaf83ee453bc3776ee010ab1361caa / CI3478 SUCCESS.

## 实际调整
SDK owns WorkflowIdentity/Call/Reply/Transport/EndpointOptions, WorkflowEndpointElement, ExternalWorkflowElement, httpWorkflowTransport. In-process NativeWorkflowContext.child unchanged. External core and HTTP adapter are separate modules; reuse SDK snapshotJson/parseJson; SDK never imports Ext. Ext Network exposes a structurally compatible ipcWorkflowTransport using existing IpcElement, has no SDK dependency. Unreleased Ext Workflow is removed, not a facade or duplicate protocol. Business owns domain contract, trusted endpoint, authorization/currentness/verification and actual effects; independent external budgets. No Kernel/Runtime redesign.

## 邻接能力复核（以实际接口、依赖和职责为准）
- Model: SDK TypedDecision/Model contracts already separate; provider/embedding/KNN and ranking remain Ext.
- Asset: SDK DefinitionPin/ArtifactReference, durable result and Memory contracts remain foundational; candidate JSON file store, adoption/rollback selection and policy are optional Ext. Do not turn a concrete evolution asset implementation into mandatory SDK policy.
- Evidence: SDK ExecutionFlow/WorkflowObservation and resolveEvidence/invalidateEvidence remain common; SourceEvidenceElement source/plan/verify report is a concrete optional Business projection, not a new universal evidence contract. Future evolution can add truly shared provenance contracts based on actual users.
- Rule/Knowledge: SDK BoundedExpression/decision/evidence and bounded vector/graph/query primitives stay; finite rule conflicts/BM25/fusion remain optional algorithms.
- Solver: SDK owns execution/resource budgets, Ext owns domain-neutral optimization algorithms. Data/Text/Evaluation/Media/Document are optional tools; no justification to move them into the mandatory core.
- No other full-package relocation required. Revisit only actual repeated common semantics, not package count or generic utility alone.

## 实际资格范围
SDK source and declarations 49 runtime values /157 public types; Ext 12 packages /36 runtime root symbols. Source quality and inventory check actual jobs, affected lint, prior exact full SDK source retrieved and verified by Git blobs. Actual staged Linux Node22.12 clean 13-pack consumer, 25/25 tests, in-process/IPC/HTTP actual calls and malformed/stale/denied/unknown replies. Three actual private SDK profiles strict TS and npm ci, light excludes Workflow/dependencies; SDK-only remote HTTP contains no Ext; Workflow combination selects Network/Solver/Asset and automatically closes Asset -> Data. See DomainHarness_SDK_COMPOSITION_BOUNDARY_ACTUAL.json and implementation receipt. Final source-quality adjustment translated production comments to Chinese; exact successor integrated build and artifact qualification still required. Previous two physical host and Windows evidence remains historical; new SDK placement needs affected successor host qualification. No merge/tag/publish.
