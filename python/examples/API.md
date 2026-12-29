# Python SDK 0.1.0 · API 索引和语言差异

TS 0.11.11 基线为 `7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`。每行对应一个声明。Python 的类型约束以 py.typed 为准。数据字段保留合同原名，异步调用须 await。

成员和参数检查覆盖调用入口及位置参数数量。它们不能单独证明行为等价。V01 另行验证契约和行为。

| TS | Python | 来源 | 类别 | 语言差异及访问方式 |
|---|---|---|---|---|
| `CorePackageMetadata` | `CorePackageMetadata` | kernel-lifecycle.ts:7 | type | 类型声明，保留字段名 |
| `DomainAppContext` | `DomainAppContext` | kernel-lifecycle.ts:17 | type | 类型声明，保留字段名 |
| `KernelLifecycle` | `KernelLifecycle` | kernel-lifecycle.ts:100 | class | 公开构造，[Symbol.asyncDispose] → aclose |
| `LifecycleInitContext` | `LifecycleInitContext` | kernel-lifecycle.ts:26 | type | 类型声明，保留字段名 |
| `LifecycleLogRecord` | `LifecycleLogRecord` | kernel-lifecycle.ts:61 | type | 类型声明，保留字段名 |
| `LifecycleLogger` | `LifecycleLogger` | kernel-lifecycle.ts:74 | type | 类型声明，保留字段名 |
| `PackageInitElement` | `PackageInitElement` | kernel-lifecycle.ts:38 | type | 类型声明，保留字段名 |
| `StaticCorePackage` | `StaticCorePackage` | kernel-lifecycle.ts:52 | type | 类型声明，保留字段名 |
| `JsonReader` | `JsonReader` | standard-files.ts:148 | class | 公开构造 |
| `StandardFileOutcome` | `StandardFileOutcome` | standard-files.ts:16 | type | 类型声明，保留字段名 |
| `StandardJsonValue` | `StandardJsonValue` | standard-files.ts:7 | type | 类型别名或联合类型 |
| `YamlReader` | `YamlReader` | standard-files.ts:156 | class | 公开构造 |
| `readJson` | `read_json` | standard-files.ts:127 | function | 蛇形函数名 |
| `readYaml` | `read_yaml` | standard-files.ts:132 | function | 蛇形函数名 |
| `writeJson` | `write_json` | standard-files.ts:137 | function | 蛇形函数名 |
| `writeYaml` | `write_yaml` | standard-files.ts:142 | function | 蛇形函数名 |
| `BoundedQueryElement` | `BoundedQueryElement` | standard-query.ts:50 | class | 公开构造 |
| `BoundedQueryLimits` | `BoundedQueryLimits` | standard-query.ts:7 | type | 类型声明，保留字段名 |
| `BoundedQueryResult` | `BoundedQueryResult` | standard-query.ts:22 | type | 类型声明，保留字段名 |
| `BoundedQueryTruncationReason` | `BoundedQueryTruncationReason` | standard-query.ts:16 | type | 类型别名或联合类型 |
| `GraphPath` | `GraphPath` | standard-vector-graph.ts:175 | type | 类型声明，保留字段名 |
| `GraphQueryElement` | `GraphQueryElement` | standard-vector-graph.ts:196 | class | 公开构造 |
| `GraphQueryLimits` | `GraphQueryLimits` | standard-vector-graph.ts:154 | type | 类型声明，保留字段名 |
| `GraphQueryOptions` | `GraphQueryOptions` | standard-vector-graph.ts:164 | type | 类型声明，保留字段名 |
| `GraphQueryResult` | `GraphQueryResult` | standard-vector-graph.ts:183 | type | 类型声明，保留字段名 |
| `TypedGraphEdge` | `TypedGraphEdge` | standard-vector-graph.ts:145 | type | 类型声明，保留字段名 |
| `VectorCandidate` | `VectorCandidate` | standard-vector-graph.ts:7 | type | 类型声明，保留字段名 |
| `VectorMatch` | `VectorMatch` | standard-vector-graph.ts:26 | type | 类型声明，保留字段名 |
| `VectorQueryElement` | `VectorQueryElement` | standard-vector-graph.ts:85 | class | 公开构造 |
| `VectorQueryOptions` | `VectorQueryOptions` | standard-vector-graph.ts:16 | type | 类型声明，保留字段名 |
| `VectorQueryResult` | `VectorQueryResult` | standard-vector-graph.ts:36 | type | 类型声明，保留字段名 |
| `BoundedExpressionElement` | `BoundedExpressionElement` | standard-expression.ts:147 | class | 公开构造 |
| `ExpressionLimits` | `ExpressionLimits` | standard-expression.ts:12 | type | 类型声明，保留字段名 |
| `ExpressionScalar` | `ExpressionScalar` | standard-expression.ts:7 | type | 类型别名或联合类型 |
| `SQLiteDatabaseElement` | `SQLiteDatabaseElement` | standard-sqlite.ts:176 | class | 公开构造 |
| `SQLiteDatabaseError` | `SQLiteDatabaseError` | standard-sqlite.ts:58 | class | 公开构造 |
| `SQLiteDatabaseOptions` | `SQLiteDatabaseOptions` | standard-sqlite.ts:28 | type | 类型声明，保留字段名 |
| `SQLiteErrorCode` | `SQLiteErrorCode` | standard-sqlite.ts:36 | type | 类型别名或联合类型 |
| `SQLiteFailureOrigin` | `SQLiteFailureOrigin` | standard-sqlite.ts:44 | type | 类型别名或联合类型 |
| `SQLiteNonThenable` | `SQLiteNonThenable` | standard-sqlite.ts:14 | type | 类型别名或联合类型 |
| `SQLiteScalar` | `SQLiteScalar` | standard-sqlite.ts:9 | type | 类型别名或联合类型 |
| `SQLiteTerminalFailureDetails` | `SQLiteTerminalFailureDetails` | standard-sqlite.ts:49 | type | 类型声明，保留字段名 |
| `SQLiteTransaction` | `SQLiteTransaction` | standard-sqlite.ts:19 | type | 类型声明，保留字段名 |
| `CliElement` | `CliElement` | standard-cli.ts:24 | class | 公开构造 |
| `CliRunOptions` | `CliRunOptions` | standard-cli.ts:10 | type | 类型声明，保留字段名 |
| `HttpElement` | `HttpElement` | standard-http.ts:88 | class | 公开构造 |
| `HttpLimits` | `HttpLimits` | standard-http.ts:5 | type | 类型声明，保留字段名 |
| `HttpRequest` | `HttpRequest` | standard-http.ts:15 | type | 类型声明，保留字段名 |
| `HttpResponse` | `HttpResponse` | standard-http.ts:25 | type | 类型声明，保留字段名 |
| `AcceptedWaitInput` | `AcceptedWaitInput` | durable-contract.ts:427 | type | 类型声明，保留字段名 |
| `AccessRequest` | `AccessRequest` | durable-contract.ts:479 | type | 类型声明，保留字段名 |
| `ArtifactReference` | `ArtifactReference` | durable-contract.ts:525 | type | 类型声明，保留字段名 |
| `ConfirmationView` | `ConfirmationView` | durable-contract.ts:312 | type | 类型声明，保留字段名 |
| `ControlAction` | `ControlAction` | durable-contract.ts:474 | type | 类型别名或联合类型 |
| `DefinitionPin` | `DefinitionPin` | durable-contract.ts:36 | type | 类型声明，保留字段名 |
| `DueWaitPage` | `DueWaitPage` | durable-contract.ts:403 | type | 类型声明，保留字段名 |
| `DueWaitView` | `DueWaitView` | durable-contract.ts:398 | type | 类型声明，保留字段名 |
| `DurableDeclarationRegistry` | `DurableDeclarationRegistry` | durable-contract.ts:438 | type | 类型声明，保留字段名 |
| `DurableErrorCode` | `DurableErrorCode` | durable-contract.ts:18 | type | 类型别名或联合类型 |
| `DurableRebindManifest` | `DurableRebindManifest` | durable-codec.ts:305 | class | 由工厂签发，静态 declare → declare，静态 definitionDigest → definition_digest |
| `DurableReply` | `DurableReply` | durable-contract.ts:29 | type | 类型声明，保留字段名 |
| `DurableResultView` | `DurableResultView` | durable-contract.ts:282 | type | 类型声明，保留字段名 |
| `DurableStoreLimits` | `DurableStoreLimits` | durable-contract.ts:62 | type | 类型声明，保留字段名 |
| `DurableValueCodec` | `DurableValueCodec` | durable-contract.ts:51 | type | 类型声明，保留字段名 |
| `DurableWorkflowDefinition` | `DurableWorkflowDefinition` | durable-contract.ts:459 | type | 类型声明，保留字段名 |
| `EffectiveStorePolicy` | `EffectiveStorePolicy` | durable-contract.ts:99 | type | 类型声明，保留字段名 |
| `KnownStoreIdentity` | `KnownStoreIdentity` | durable-contract.ts:495 | type | 类型声明，保留字段名 |
| `MemoryCandidate` | `MemoryCandidate` | durable-contract.ts:328 | type | 类型声明，保留字段名 |
| `MemoryDomain` | `MemoryDomain` | durable-contract.ts:357 | type | 类型声明，保留字段名 |
| `MemoryField` | `MemoryField` | durable-contract.ts:334 | type | 类型声明，保留字段名 |
| `MemoryFields` | `MemoryFields` | durable-contract.ts:341 | type | 类型别名或联合类型 |
| `MemoryMetadata` | `MemoryMetadata` | durable-contract.ts:317 | type | 类型声明，保留字段名 |
| `MemoryPage` | `MemoryPage` | durable-contract.ts:351 | type | 类型声明，保留字段名 |
| `MemoryQuery` | `MemoryQuery` | durable-contract.ts:346 | type | 类型声明，保留字段名 |
| `MemoryRecord` | `MemoryRecord` | durable-contract.ts:322 | type | 类型声明，保留字段名 |
| `MemoryRef` | `MemoryRef` | durable-contract.ts:302 | type | 类型声明，保留字段名 |
| `MemoryScope` | `MemoryScope` | durable-contract.ts:297 | type | 类型声明，保留字段名 |
| `MemoryScopeKind` | `MemoryScopeKind` | durable-contract.ts:292 | type | 类型别名或联合类型 |
| `OperationAdapter` | `OperationAdapter` | durable-contract.ts:548 | type | 类型声明，保留字段名 |
| `OperationObservation` | `OperationObservation` | durable-contract.ts:536 | type | 类型声明，保留字段名 |
| `OperationReadback` | `OperationReadback` | durable-contract.ts:543 | type | 类型声明，保留字段名 |
| `OperationRef` | `OperationRef` | durable-contract.ts:531 | type | 类型声明，保留字段名 |
| `OwnerIncarnation` | `OwnerIncarnation` | durable-contract.ts:484 | type | 类型声明，保留字段名 |
| `PendingWaitView` | `PendingWaitView` | durable-contract.ts:392 | type | 类型声明，保留字段名 |
| `RunPage` | `RunPage` | durable-contract.ts:287 | type | 类型声明，保留字段名 |
| `RunPhase` | `RunPhase` | durable-contract.ts:267 | type | 类型别名或联合类型 |
| `RunView` | `RunView` | durable-contract.ts:275 | type | 类型声明，保留字段名 |
| `SourceReference` | `SourceReference` | durable-contract.ts:307 | type | 类型声明，保留字段名 |
| `StoreOptions` | `StoreOptions` | durable-contract.ts:518 | type | 类型声明，保留字段名 |
| `TrustedHostPolicy` | `TrustedHostPolicy` | durable-contract.ts:506 | type | 类型声明，保留字段名 |
| `TrustedTime` | `TrustedTime` | durable-contract.ts:501 | type | 类型声明，保留字段名 |
| `WaitEvent` | `WaitEvent` | durable-contract.ts:414 | type | 类型声明，保留字段名 |
| `WaitKind` | `WaitKind` | durable-contract.ts:376 | type | 类型别名或联合类型 |
| `WaitSource` | `WaitSource` | durable-contract.ts:386 | type | 类型声明，保留字段名 |
| `WaitSpec` | `WaitSpec` | durable-contract.ts:408 | type | 类型声明，保留字段名 |
| `WaitVerification` | `WaitVerification` | durable-contract.ts:381 | type | 类型声明，保留字段名 |
| `defaultDurableStoreLimits` | `default_durable_store_limits` | durable-contract.ts:133 | function | 蛇形函数名 |
| `validateArtifactReference` | `validate_artifact_reference` | durable-artifact.ts:27 | function | 异步 蛇形函数名 |
| `executeDurableOperation` | `execute_durable_operation` | durable-operation.ts:54 | function | 异步 蛇形函数名 |
| `ClientWorkflowStoreElement` | `ClientWorkflowStoreElement` | durable-workflow.ts:128 | class | 由工厂签发，configureLimits → configure_limits，inspectIdentity → inspect_identity，inspectLimits → inspect_limits，listDue → list_due，observeOperation → observe_operation，静态 open → open |
| `DurableWorkflowElement` | `DurableWorkflowElement` | durable-workflow.ts:17 | class | 由工厂签发，acknowledgeResult → acknowledge_result，acknowledgeWaitPublication → acknowledge_wait_publication，listPendingWaits → list_pending_waits，pendingWait → pending_wait，readResult → read_result，resolveWait → resolve_wait |
| `WorkflowMemoryElement` | `WorkflowMemoryElement` | durable-workflow.ts:75 | class | 由工厂签发，queryMetadata → query_metadata |
| `ContextProjection` | `ContextProjection` | workflow-memory-context.ts:117 | type | 类型声明，保留字段名 |
| `MemorySelection` | `MemorySelection` | workflow-memory-context.ts:16 | type | 类型声明，保留字段名 |
| `PreparedMemoryModelRequest` | `PreparedMemoryModelRequest` | workflow-memory-context.ts:206 | type | 类型别名或联合类型 |
| `assembleMemoryModelRequest` | `assemble_memory_model_request` | workflow-memory-context.ts:214 | function | 蛇形函数名 |
| `compactMemoryContext` | `compact_memory_context` | workflow-memory-context.ts:153 | function | 蛇形函数名 |
| `generateMemoryModel` | `generate_memory_model` | model.ts:86 | function | 异步 蛇形函数名 |
| `selectMemoryContext` | `select_memory_context` | workflow-memory-context.ts:140 | function | 蛇形函数名 |
| `validateMemoryArtifact` | `validate_memory_artifact` | workflow-memory-context.ts:184 | function | 异步 蛇形函数名 |
| `CandidateAssessment` | `CandidateAssessment` | standard-candidates.ts:28 | type | 类型声明，保留字段名 |
| `CandidateEntry` | `CandidateEntry` | standard-candidates.ts:11 | type | 类型声明，保留字段名 |
| `CandidatePreparation` | `CandidatePreparation` | standard-candidates.ts:49 | type | 类型声明，保留字段名 |
| `CandidateProjection` | `CandidateProjection` | standard-candidates.ts:34 | type | 类型声明，保留字段名 |
| `CandidateSource` | `CandidateSource` | standard-candidates.ts:21 | type | 类型声明，保留字段名 |
| `DecisionCondition` | `DecisionCondition` | standard-decision.ts:6 | type | 类型别名或联合类型 |
| `DecisionDescription` | `DecisionDescription` | standard-decision.ts:11 | type | 类型声明，保留字段名 |
| `DecisionSelection` | `DecisionSelection` | standard-decision.ts:29 | type | 类型声明，保留字段名 |
| `EvidenceContext` | `EvidenceContext` | standard-evidence.ts:29 | type | 类型声明，保留字段名 |
| `EvidenceDependency` | `EvidenceDependency` | standard-evidence.ts:54 | type | 类型声明，保留字段名 |
| `EvidenceInvalidation` | `EvidenceInvalidation` | standard-evidence.ts:59 | type | 类型声明，保留字段名 |
| `EvidenceObservation` | `EvidenceObservation` | standard-evidence.ts:12 | type | 类型声明，保留字段名 |
| `EvidenceOrigin` | `EvidenceOrigin` | standard-evidence.ts:7 | type | 类型别名或联合类型 |
| `EvidenceRequirement` | `EvidenceRequirement` | standard-evidence.ts:21 | type | 类型声明，保留字段名 |
| `EvidenceResolution` | `EvidenceResolution` | standard-evidence.ts:39 | type | 类型声明，保留字段名 |
| `InteractionCandidate` | `InteractionCandidate` | interaction-protocol.ts:6 | type | 类型声明，保留字段名 |
| `InteractionField` | `InteractionField` | interaction-protocol.ts:26 | type | 类型声明，保留字段名 |
| `invalidateEvidence` | `invalidate_evidence` | standard-evidence.ts:151 | function | 蛇形函数名 |
| `prepareCandidates` | `prepare_candidates` | standard-candidates.ts:72 | function | 蛇形函数名 |
| `resolveEvidence` | `resolve_evidence` | standard-evidence.ts:87 | function | 蛇形函数名 |
| `selectNextDecision` | `select_next_decision` | standard-decision.ts:40 | function | 蛇形函数名 |
| `ClarificationElement` | `ClarificationElement` | standard-clarification.ts:150 | class | 由工厂签发，静态 prepare → prepare |
| `ClarificationField` | `ClarificationField` | standard-clarification.ts:17 | type | 类型声明，保留字段名 |
| `ClarificationPreparation` | `ClarificationPreparation` | standard-clarification.ts:135 | type | 类型声明，保留字段名 |
| `ClarificationResponse` | `ClarificationResponse` | standard-clarification.ts:33 | type | 类型声明，保留字段名 |
| `InteractionDecision` | `InteractionDecision` | standard-interaction.ts:18 | type | 类型声明，保留字段名 |
| `InteractionElement` | `InteractionElement` | standard-interaction.ts:56 | class | 公开构造，runIn → run_in |
| `InteractionEvent` | `InteractionEvent` | standard-interaction.ts:26 | type | 类型声明，保留字段名 |
| `InteractionPrompt` | `InteractionPrompt` | interaction-protocol.ts:49 | type | 类型声明，保留字段名 |
| `InteractionPromptSpec` | `InteractionPromptSpec` | interaction-protocol.ts:38 | type | 类型声明，保留字段名 |
| `InteractionRecord` | `InteractionRecord` | interaction-protocol.ts:67 | type | 类型声明，保留字段名 |
| `InteractionResponse` | `InteractionResponse` | interaction-protocol.ts:57 | type | 类型声明，保留字段名 |
| `InteractionScope` | `InteractionScope` | standard-interaction.ts:34 | type | 类型声明，保留字段名 |
| `InteractionSubmitResult` | `InteractionSubmitResult` | interaction-protocol.ts:83 | type | 类型声明，保留字段名 |
| `runInteractiveRecognitionHandling` | `run_interactive_recognition_handling` | standard-interactive-recognition.ts:12 | function | 异步 蛇形函数名 |
| `ModelElement` | `ModelElement` | model.ts:19 | class | 公开构造 |
| `ModelProfile` | `ModelProfile` | model-contract.ts:7 | type | 类型声明，保留字段名 |
| `ModelRequest` | `ModelRequest` | model-contract.ts:43 | type | 类型声明，保留字段名 |
| `ModelToolCall` | `ModelToolCall` | model-contract.ts:25 | type | 类型声明，保留字段名 |
| `ModelToolDescription` | `ModelToolDescription` | model-contract.ts:20 | type | 类型声明，保留字段名 |
| `ModelToolResult` | `ModelToolResult` | model-contract.ts:30 | type | 类型声明，保留字段名 |
| `ModelTurn` | `ModelTurn` | model-contract.ts:35 | type | 类型声明，保留字段名 |
| `TypedDecisionAdapter` | `TypedDecisionAdapter` | standard-typed-decision.ts:37 | type | 类型声明，保留字段名 |
| `TypedDecisionElement` | `TypedDecisionElement` | standard-typed-decision.ts:53 | class | 公开构造 |
| `TypedDecisionProjection` | `TypedDecisionProjection` | standard-typed-decision.ts:11 | type | 类型声明，保留字段名 |
| `TypedDecisionRequest` | `TypedDecisionRequest` | standard-typed-decision.ts:21 | type | 类型声明，保留字段名 |
| `TypedDecisionResult` | `TypedDecisionResult` | standard-typed-decision.ts:31 | type | 类型声明，保留字段名 |
| `ExternalWorkflowElement` | `ExternalWorkflowElement` | standard-external-workflow.ts:72 | class | 公开构造 |
| `WorkflowCall` | `WorkflowCall` | standard-external-workflow.ts:16 | type | 类型声明，保留字段名 |
| `WorkflowEndpointElement` | `WorkflowEndpointElement` | standard-external-workflow.ts:48 | class | 公开构造 |
| `WorkflowEndpointOptions` | `WorkflowEndpointOptions` | standard-external-workflow.ts:31 | type | 类型声明，保留字段名 |
| `WorkflowIdentity` | `WorkflowIdentity` | standard-external-workflow.ts:11 | type | 类型声明，保留字段名 |
| `WorkflowReply` | `WorkflowReply` | standard-external-workflow.ts:21 | type | 类型声明，保留字段名 |
| `WorkflowTransport` | `WorkflowTransport` | standard-external-workflow.ts:26 | type | 类型别名或联合类型 |
| `httpWorkflowTransport` | `http_workflow_transport` | standard-workflow-http.ts:8 | function | 蛇形函数名 |
| `StandardWorkflowOutcome` | `StandardWorkflowOutcome` | standard-workflow.ts:13 | type | 类型声明，保留字段名 |
| `WorkflowElement` | `WorkflowElement` | standard-workflow.ts:24 | class | 抽象基类 |
| `XStateWorkflowElement` | `XStateWorkflowElement` | standard-workflow.ts:35 | class | 公开构造，runIn → run_in |
| `ExecutionFlowRecord` | `ExecutionFlowRecord` | workflow-managed-contract.ts:143 | type | 类型声明，保留字段名 |
| `ExecutionFlowSnapshot` | `ExecutionFlowSnapshot` | workflow-managed-contract.ts:160 | type | 类型声明，保留字段名 |
| `ModelUsage` | `ModelUsage` | workflow-managed-contract.ts:104 | type | 类型声明，保留字段名 |
| `NativeWorkflowContext` | `NativeWorkflowContext` | native-workflow-composition.ts:528 | class | 借用作用域，invokeOutcome → invoke_outcome，recordDecision → record_decision，recordModelDecision → record_model_decision，runId → run_id，scopeId → scope_id |
| `StandardWorkflowSession` | `StandardWorkflowSession` | native-workflow-composition.ts:804 | class | 公开构造，executionFlow → execution_flow |
| `WorkflowActorOptions` | `WorkflowActorOptions` | workflow-managed-contract.ts:209 | type | 类型声明，保留字段名 |
| `WorkflowAttempt` | `WorkflowAttempt` | workflow-managed-contract.ts:179 | type | 类型声明，保留字段名 |
| `WorkflowCompletionPolicy` | `WorkflowCompletionPolicy` | workflow-managed-contract.ts:67 | type | 类型声明，保留字段名 |
| `WorkflowContextView` | `WorkflowContextView` | workflow-managed-contract.ts:79 | type | 类型声明，保留字段名 |
| `WorkflowControlLimits` | `WorkflowControlLimits` | workflow-managed-contract.ts:13 | type | 类型声明，保留字段名 |
| `WorkflowControlOptions` | `WorkflowControlOptions` | workflow-managed-contract.ts:25 | type | 类型声明，保留字段名 |
| `WorkflowKnowledgeFrame` | `WorkflowKnowledgeFrame` | workflow-managed-contract.ts:48 | type | 类型声明，保留字段名 |
| `WorkflowKnowledgePolicy` | `WorkflowKnowledgePolicy` | workflow-managed-contract.ts:56 | type | 类型声明，保留字段名 |
| `WorkflowLimits` | `WorkflowLimits` | native-workflow-composition.ts:17 | type | 类型声明，保留字段名 |
| `WorkflowNode` | `WorkflowNode` | workflow-managed-contract.ts:187 | type | 类型声明，保留字段名 |
| `WorkflowNodeOptions` | `WorkflowNodeOptions` | workflow-managed-contract.ts:169 | type | 类型声明，保留字段名 |
| `WorkflowObservation` | `WorkflowObservation` | workflow-managed-contract.ts:113 | type | 类型声明，保留字段名 |
| `WorkflowOccurrence` | `WorkflowOccurrence` | workflow-managed-contract.ts:38 | type | 类型声明，保留字段名 |
| `WorkflowRoutes` | `WorkflowRoutes` | native-workflow-composition.ts:45 | type | 类型声明，保留字段名 |
| `WorkflowTerminalContext` | `WorkflowTerminalContext` | workflow-managed-contract.ts:95 | type | 类型声明，保留字段名 |
| `routeWorkflowOutcome` | `route_workflow_outcome` | native-workflow-composition.ts:53 | function | 异步 蛇形函数名 |
| `runRecognitionHandling` | `run_recognition_handling` | native-workflow-composition.ts:933 | function | 异步 蛇形函数名 |
| `WorkflowCapability` | `WorkflowCapability` | workflow-region-contract.ts:88 | type | 类型声明，保留字段名 |
| `WorkflowEdit` | `WorkflowEdit` | workflow-region-contract.ts:33 | type | 类型声明，保留字段名 |
| `WorkflowFunctionBinding` | `WorkflowFunctionBinding` | workflow-region-contract.ts:74 | type | 类型声明，保留字段名 |
| `WorkflowNodeProposal` | `WorkflowNodeProposal` | workflow-region-contract.ts:23 | type | 类型声明，保留字段名 |
| `WorkflowRegionDefinition` | `WorkflowRegionDefinition` | workflow-region-contract.ts:94 | type | 类型声明，保留字段名 |
| `WorkflowRegionLimits` | `WorkflowRegionLimits` | workflow-region-contract.ts:53 | type | 类型声明，保留字段名 |
| `WorkflowRegionProposal` | `WorkflowRegionProposal` | workflow-region-contract.ts:44 | type | 类型声明，保留字段名 |
| `WorkflowRegionView` | `WorkflowRegionView` | workflow-region-contract.ts:63 | type | 类型声明，保留字段名 |
| `WorkflowSlot` | `WorkflowSlot` | workflow-slots.ts:28 | type | 类型声明，保留字段名 |
| `WorkflowSlotBinding` | `WorkflowSlotBinding` | workflow-region-contract.ts:14 | type | 类型声明，保留字段名 |
| `WorkflowSlotReader` | `WorkflowSlotReader` | workflow-slots.ts:37 | type | 类型声明，保留字段名 |
| `WorkflowSlotWriter` | `WorkflowSlotWriter` | workflow-slots.ts:45 | type | 类型声明，保留字段名 |
| `bindWorkflowFunction` | `bind_workflow_function` | workflow-capabilities.ts:121 | function | 蛇形函数名 |
| `bindWorkflowRegion` | `bind_workflow_region` | workflow-capabilities.ts:130 | function | 蛇形函数名 |
| `createWorkflowSlot` | `create_workflow_slot` | workflow-slots.ts:53 | function | 蛇形函数名 |
| `runWorkflowRegion` | `run_workflow_region` | workflow-region.ts:663 | function | 异步 蛇形函数名 |
