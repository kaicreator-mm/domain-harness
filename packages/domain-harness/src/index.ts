/** DomainHarness 是语言原生 SDK，不提供自定义 Package Loader / 旧版 Boot。 */
export { KernelLifecycle } from './kernel-lifecycle.js';
export type { CorePackageMetadata, DomainAppContext, LifecycleInitContext, PackageInitElement, StaticCorePackage, LifecycleLogRecord, LifecycleLogger } from './kernel-lifecycle.js';
export { WorkflowElement, XStateWorkflowElement } from './standard-workflow.js';
export type { StandardWorkflowOutcome } from './standard-workflow.js';
export { JsonReader, YamlReader, readJson, readYaml, writeJson, writeYaml } from './standard-files.js';
export type { StandardJsonValue, StandardFileOutcome } from './standard-files.js';
export { NativeWorkflowContext, StandardWorkflowSession, routeWorkflowOutcome, runRecognitionHandling } from './native-workflow-composition.js';
export type { WorkflowLimits, WorkflowRoutes } from './native-workflow-composition.js';
export { BoundedQueryElement } from './standard-query.js';
export type { BoundedQueryLimits, BoundedQueryTruncationReason, BoundedQueryResult } from './standard-query.js';
export { SQLiteDatabaseElement, SQLiteDatabaseError } from './standard-sqlite.js';
export type { SQLiteScalar, SQLiteNonThenable, SQLiteTransaction, SQLiteDatabaseOptions, SQLiteErrorCode, SQLiteFailureOrigin, SQLiteTerminalFailureDetails } from './standard-sqlite.js';
export { VectorQueryElement, GraphQueryElement } from './standard-vector-graph.js';
export type { VectorCandidate, VectorQueryOptions, VectorMatch, VectorQueryResult, TypedGraphEdge, GraphQueryLimits, GraphQueryOptions, GraphPath, GraphQueryResult } from './standard-vector-graph.js';
export { BoundedExpressionElement } from './standard-expression.js';
export type { ExpressionScalar, ExpressionLimits } from './standard-expression.js';
export { CliElement } from './standard-cli.js';
export type { CliRunOptions } from './standard-cli.js';
export { HttpElement } from './standard-http.js';
export type { HttpLimits, HttpRequest, HttpResponse } from './standard-http.js';
export { InteractionElement } from './standard-interaction.js';
export type { InteractionCandidate, InteractionField, InteractionEvent, InteractionPrompt, InteractionPromptSpec, InteractionRecord, InteractionResponse, InteractionSubmitResult, InteractionDecision, InteractionScope } from './standard-interaction.js';
export { resolveEvidence, invalidateEvidence } from './standard-evidence.js';
export type { EvidenceOrigin, EvidenceObservation, EvidenceRequirement, EvidenceContext, EvidenceResolution, EvidenceDependency, EvidenceInvalidation } from './standard-evidence.js';
export { selectNextDecision } from './standard-decision.js';
export type { DecisionCondition, DecisionDescription, DecisionSelection } from './standard-decision.js';
export { prepareCandidates } from './standard-candidates.js';
export type { CandidateEntry, CandidateSource, CandidateAssessment, CandidateProjection, CandidatePreparation } from './standard-candidates.js';
export { ClarificationElement } from './standard-clarification.js';
export type { ClarificationField, ClarificationPreparation, ClarificationResponse } from './standard-clarification.js';
export { runInteractiveRecognitionHandling } from './standard-interactive-recognition.js';
export type { WorkflowControlLimits, WorkflowControlOptions, WorkflowOccurrence, WorkflowKnowledgeFrame, WorkflowKnowledgePolicy, WorkflowCompletionPolicy, WorkflowContextView, WorkflowTerminalContext, ModelUsage, WorkflowObservation, ExecutionFlowRecord, ExecutionFlowSnapshot } from './workflow-managed-contract.js';
export type { WorkflowNode, WorkflowNodeOptions, WorkflowAttempt } from './workflow-managed-contract.js';
export type { WorkflowActorOptions } from './workflow-managed-contract.js';
export { createWorkflowSlot } from './workflow-slots.js';
export type { WorkflowSlot, WorkflowSlotReader, WorkflowSlotWriter } from './workflow-slots.js';
export { bindWorkflowFunction, bindWorkflowRegion } from './workflow-capabilities.js';
export type { WorkflowSlotBinding, WorkflowNodeProposal, WorkflowEdit, WorkflowRegionProposal, WorkflowRegionLimits, WorkflowRegionView, WorkflowFunctionBinding, WorkflowCapability, WorkflowRegionDefinition } from './workflow-region-contract.js';
export { runWorkflowRegion } from './workflow-region.js';
export { ModelElement } from './model.js';
export type { ModelProfile, ModelToolDescription, ModelToolCall, ModelToolResult, ModelTurn, ModelRequest } from './model-contract.js';

export { ClientWorkflowStoreElement, DurableWorkflowElement, WorkflowMemoryElement } from './durable-workflow.js';
export { DurableRebindManifest } from './durable-codec.js';
export { defaultDurableStoreLimits } from './durable-contract.js';
export type { DurableErrorCode, DurableReply, DefinitionPin, DurableValueCodec, DurableStoreLimits, EffectiveStorePolicy, RunPhase, RunView, DurableResultView, RunPage, DurableWorkflowDefinition, DurableDeclarationRegistry, StoreOptions, TrustedHostPolicy, KnownStoreIdentity, OwnerIncarnation, TrustedTime, AccessRequest, MemoryScope, MemoryScopeKind, MemoryRef, SourceReference, ConfirmationView, MemoryMetadata, MemoryRecord, MemoryCandidate, MemoryField, MemoryFields, MemoryQuery, MemoryPage, MemoryDomain } from './durable-contract.js';

export { executeDurableOperation } from './durable-operation.js';
export type { OperationRef, OperationObservation, OperationReadback, OperationAdapter } from './durable-contract.js';
export { validateArtifactReference } from './durable-artifact.js';
export type { ArtifactReference } from './durable-contract.js';
/** T04 持久等待、到期观察与已接受输入的公共类型；到期页只是观察，不是回调或推进许可。 */
export type { ControlAction, WaitKind, WaitVerification, WaitSource, WaitSpec, WaitEvent, PendingWaitView, AcceptedWaitInput, DueWaitView, DueWaitPage } from './durable-contract.js';

export { selectMemoryContext, compactMemoryContext, validateMemoryArtifact, assembleMemoryModelRequest } from './workflow-memory-context.js';
export { generateMemoryModel } from './model.js';
export type { MemorySelection, ContextProjection, PreparedMemoryModelRequest } from './workflow-memory-context.js';

export { TypedDecisionElement } from './standard-typed-decision.js';
export type { TypedDecisionAdapter, TypedDecisionProjection, TypedDecisionRequest, TypedDecisionResult } from './standard-typed-decision.js';

export {WorkflowEndpointElement,ExternalWorkflowElement} from './standard-external-workflow.js';
export type {WorkflowIdentity,WorkflowCall,WorkflowReply,WorkflowTransport,WorkflowEndpointOptions} from './standard-external-workflow.js';
export {httpWorkflowTransport} from './standard-workflow-http.js';
