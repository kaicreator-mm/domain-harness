# SDK 能力及成员目录

由实际根声明、源码文档分类及独立公开合同生成；不是 Runtime registry。包根 import，签名位置为安装包 dist/。按场景读 [指南](../SKILL.md)，领域规则和权限仍由应用负责。

成员范围：列出 DH 声明拥有的公开构造、静态/实例成员及支持合同。外部继承的 JavaScript Error/Node API（如 name/message/stack 或平台静态方法）是外部合同，不计入 DH 自有能力；如需使用请查相应平台声明。符号成员使用源码可读写法（如 [Symbol.asyncDispose]），不把编译器生成的内部 __@ 名称当作公开 API。不要用反射出来的全部继承成员替代声明目录。

## lifecycle

[适用场景、限制与示例](capabilities/lifecycle.md)

### CorePackageMetadata

- 分类：`type`；声明：`dist/kernel-lifecycle.d.ts`
- 职责：Core 插件的执行元数据；顺序的结构合法性由生成者检查。
- 类型声明：`interface CorePackageMetadata { readonly id: string; readonly role: 'core'; readonly order: number; }`
- `CorePackageMetadata#id` · contract property readonly：`string`
- `CorePackageMetadata#order` · contract property readonly：`number`
- `CorePackageMetadata#role` · contract property readonly：`"core"`

### DomainAppContext

- 分类：`type`；声明：`dist/kernel-lifecycle.d.ts`
- 职责：应用自有上下文的最小 appId 合同。
- 类型声明：`interface DomainAppContext { readonly appId: string; }`
- `DomainAppContext#appId` · contract property readonly：`string`

### KernelLifecycle

- 分类：`kdp-element`；声明：`dist/kernel-lifecycle.d.ts`
- 职责：最小 KDP 生命周期 Element： 静态 Core.Order、可选 Init、真实进入记录、逆序 Exit、未处理错误最后兜底。 关闭屏障与等待在途 Init 是资源正确释放所必需，不重新验证 Package 正确性。
- 获取方式：public constructor / new
- 构造声明：`<Context extends DomainAppContext = DomainAppContext>(cores: readonly StaticCorePackage<Context>[], logger?: LifecycleLogger): KernelLifecycle<Context>`
- `KernelLifecycle#[Symbol.asyncDispose]` · instance method：`() => Promise<void>`；调用：`(): Promise<void>`
- `KernelLifecycle#execute` · instance method：`<T>(business: () => T \| Promise<T>) => Promise<T>`；调用：`<T>(business: () => T \| Promise<T>): Promise<T>`
- `KernelLifecycle#run` · instance method：`<T>(context: Context, business: () => T \| Promise<T>) => Promise<T>`；调用：`<T>(context: Context, business: () => T \| Promise<T>): Promise<T>`
- `KernelLifecycle#start` · instance method：`(context: Context) => Promise<void>`；调用：`(context: Context): Promise<void>`

### LifecycleInitContext

- 分类：`type`；声明：`dist/kernel-lifecycle.d.ts`
- 职责：透传应用自有 Context 类型，SDK 不要求额外的 Context 容器或固定业务字段。
- 类型声明：`type LifecycleInitContext<Context extends DomainAppContext = DomainAppContext> = Context & { readonly enter: (element: PackageInitElement<Context>, componentId?: string) => Promise<void>; }`
- `LifecycleInitContext#appId` · contract property readonly：`string`
- `LifecycleInitContext#enter` · contract callback readonly：`(element: PackageInitElement<Context>, componentId?: string) => Promise<void>`；调用：`(element: PackageInitElement<Context>, componentId?: string): Promise<void>`

### LifecycleLogger

- 分类：`type`；声明：`dist/kernel-lifecycle.d.ts`
- 职责：宿主提供的生命周期日志接收器。
- 类型声明：`interface LifecycleLogger { error(record: LifecycleLogRecord): void; }`
- `LifecycleLogger#error` · contract method：`(record: LifecycleLogRecord) => void`；调用：`(record: LifecycleLogRecord): void`

### LifecycleLogRecord

- 分类：`type`；声明：`dist/kernel-lifecycle.d.ts`
- 职责：脱敏生命周期错误记录。
- 类型声明：`interface LifecycleLogRecord { readonly event: 'DH_KDP_UNHANDLED' \| 'DH_KDP_EXIT_FAILED'; readonly stage: 'init' \| 'business' \| 'exit'; readonly message: string; readonly componentId?: string; readonly entryIndex?: number; readonly reasonCode?: 'EXIT_HOOK_FAILED'; }`
- `LifecycleLogRecord#componentId` · contract property readonly optional：`string`
- `LifecycleLogRecord#entryIndex` · contract property readonly optional：`number`
- `LifecycleLogRecord#event` · contract property readonly：`"DH_KDP_UNHANDLED" \| "DH_KDP_EXIT_FAILED"`
- `LifecycleLogRecord#message` · contract property readonly：`string`
- `LifecycleLogRecord#reasonCode` · contract property readonly optional：`"EXIT_HOOK_FAILED"`
- `LifecycleLogRecord#stage` · contract property readonly：`"init" \| "business" \| "exit"`

### PackageInitElement

- 分类：`type`；声明：`dist/kernel-lifecycle.d.ts`
- 职责：可选 Init 与 Exit 的生命周期合同。
- 类型声明：`interface PackageInitElement<Context extends DomainAppContext = DomainAppContext> { readonly start: (context: LifecycleInitContext<Context>) => void \| Promise<void>; [Symbol.asyncDispose]?(): void \| Promise<void>; }`
- `PackageInitElement#[Symbol.asyncDispose]` · contract method optional：`() => void \| Promise<void>`；调用：`(): void \| Promise<void>`
- `PackageInitElement#start` · contract callback readonly：`(context: LifecycleInitContext<Context>) => void \| Promise<void>`；调用：`(context: LifecycleInitContext<Context>): void \| Promise<void>`

### StaticCorePackage

- 分类：`type`；声明：`dist/kernel-lifecycle.d.ts`
- 职责：静态导入的 ESM Package 模块形状，而不是运行时插件管理对象。
- 类型声明：`interface StaticCorePackage<Context extends DomainAppContext = DomainAppContext> { readonly packageMeta: CorePackageMetadata; readonly Init?: new () => PackageInitElement<Context>; }`
- `StaticCorePackage#Init` · contract constructor-value readonly optional：`new () => PackageInitElement<Context>`；构造：`(): PackageInitElement<Context>`
- `StaticCorePackage#packageMeta` · contract property readonly：`CorePackageMetadata`

## workflow

[适用场景、限制与示例](capabilities/workflow.md)

### AcceptedWaitInput

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：已接受等待输入：由持久已接受事件重水化的类型化值，不是授权或可重放的凭据。
- 类型声明：`interface AcceptedWaitInput<P> { readonly eventId: string; readonly waitId: string; readonly sourceId: string; readonly value: P; }`
- `AcceptedWaitInput#eventId` · contract property readonly：`string`
- `AcceptedWaitInput#sourceId` · contract property readonly：`string`
- `AcceptedWaitInput#value` · contract property readonly：`P`
- `AcceptedWaitInput#waitId` · contract property readonly：`string`

### AccessRequest

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：由应用授权策略检查的作用域和操作。
- 类型声明：`interface AccessRequest { readonly action: 'create' \| 'read' \| 'memory-read' \| 'memory-write' \| 'advance' \| 'dispatch' \| 'control' \| 'restore' \| 'settle' \| 'configure-limits'; readonly scope: MemoryScope; readonly runId?: string; }`
- `AccessRequest#action` · contract property readonly：`"create" \| "read" \| "memory-read" \| "memory-write" \| "advance" \| "dispatch" \| "control" \| "restore" \| "settle" \| "configure-limits"`
- `AccessRequest#runId` · contract property readonly optional：`string`
- `AccessRequest#scope` · contract property readonly：`MemoryScope`

### ArtifactReference

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：类型化外部资源引用，不是资源本身或可转授的权限。
- 类型声明：`interface ArtifactReference { readonly id: string; readonly owner: MemoryScope; readonly runId: string; readonly occurrenceId: string; readonly resourceKind: string; readonly version: string; readonly digest?: string; }`
- `ArtifactReference#digest` · contract property readonly optional：`string`
- `ArtifactReference#id` · contract property readonly：`string`
- `ArtifactReference#occurrenceId` · contract property readonly：`string`
- `ArtifactReference#owner` · contract property readonly：`MemoryScope`
- `ArtifactReference#resourceKind` · contract property readonly：`string`
- `ArtifactReference#runId` · contract property readonly：`string`
- `ArtifactReference#version` · contract property readonly：`string`

### assembleMemoryModelRequest

- 分类：`function`；声明：`dist/workflow-memory-context.d.ts`
- 职责：只从真实当前投影组装有限请求；保留实际已签发的 assistant turn 身份。
- 调用签名：`<M extends object>(root: NativeWorkflowContext, memory: WorkflowMemoryElement<M>, request: ModelRequest, projection: ContextProjection): DurableReply<PreparedMemoryModelHandle>`

### bindWorkflowFunction

- 分类：`function`；声明：`dist/workflow-capabilities.d.ts`
- 职责：绑定已声明的原生 Function 与输入、输出类型；不执行、不授予区域权限。
- 调用签名：`<I, O>(binding: WorkflowFunctionBinding<I, O>): WorkflowCapability`

### bindWorkflowRegion

- 分类：`function`；声明：`dist/workflow-capabilities.d.ts`
- 职责：绑定可生成子区域的可信工厂；实际子流程使用同一个受控节点 envelope。
- 调用签名：`<I, O>(binding: RegionBinding<I, O>): WorkflowCapability`

### ClientWorkflowStoreElement

- 分类：`standard-element`；声明：`dist/durable-workflow.d.ts`
- 职责：本地客户端 Memory/Workflow 状态的受信存储入口，不是外部业务数据库。
- 获取方式：仅 factory / 不可直接 new
- `ClientWorkflowStoreElement#bind` · instance method：`<I, M extends object, S, O, C extends string>(definition: DurableWorkflowDefinition<I, M, S, O, C>) => DurableReply<DurableWorkflowElement<I, M, S, O, C>>`；调用：`<I, M extends object, S, O, C extends string>(definition: DurableWorkflowDefinition<I, M, S, O, C>): DurableReply<DurableWorkflowElement<I, M, S, O, C>>`
- `ClientWorkflowStoreElement#close` · instance method：`() => DurableReply<void>`；调用：`(): DurableReply<void>`
- `ClientWorkflowStoreElement#configureLimits` · instance method：`(expectedRevision: number, limits: Readonly<Partial<DurableStoreLimits>>) => DurableReply<EffectiveStorePolicy>`；调用：`(expectedRevision: number, limits: Readonly<Partial<DurableStoreLimits>>): DurableReply<EffectiveStorePolicy>`
- `ClientWorkflowStoreElement#control` · instance method：`(runId: string, expectedControlRevision: number, action: ControlAction) => DurableReply<RunView>`；调用：`(runId: string, expectedControlRevision: number, action: ControlAction): DurableReply<RunView>`
- `ClientWorkflowStoreElement#inspect` · instance method：`(runId: string) => DurableReply<RunView>`；调用：`(runId: string): DurableReply<RunView>`
- `ClientWorkflowStoreElement#inspectIdentity` · instance method：`() => DurableReply<KnownStoreIdentity>`；调用：`(): DurableReply<KnownStoreIdentity>`
- `ClientWorkflowStoreElement#inspectLimits` · instance method：`() => DurableReply<EffectiveStorePolicy>`；调用：`(): DurableReply<EffectiveStorePolicy>`
- `ClientWorkflowStoreElement#list` · instance method：`(limit: number, cursor?: string) => DurableReply<RunPage>`；调用：`(limit: number, cursor?: string): DurableReply<RunPage>`
- `ClientWorkflowStoreElement#listDue` · instance method：`(limit: number, cursor?: string) => DurableReply<DueWaitPage>`；调用：`(limit: number, cursor?: string): DurableReply<DueWaitPage>`
- `ClientWorkflowStoreElement#memory` · instance method：`<M extends object>(domain: MemoryDomain<M>) => DurableReply<WorkflowMemoryElement<M>>`；调用：`<M extends object>(domain: MemoryDomain<M>): DurableReply<WorkflowMemoryElement<M>>`
- `ClientWorkflowStoreElement#observeOperation` · instance method：`(operationId: string) => Promise<DurableReply<OperationObservation>>`；调用：`(operationId: string): Promise<DurableReply<OperationObservation>>`
- `ClientWorkflowStoreElement.open` · static method：`(options: StoreOptions, mode: "create-new" \| "open-known") => DurableReply<ClientWorkflowStoreElement>`；调用：`(options: StoreOptions, mode: "create-new" \| "open-known"): DurableReply<ClientWorkflowStoreElement>`

### compactMemoryContext

- 分类：`function`；声明：`dist/workflow-memory-context.d.ts`
- 职责：压缩只从同一实际作用域签发的引用重新读取；不会把旧文本当成当前事实。
- 调用签名：`<M extends object>(root: NativeWorkflowContext, memory: WorkflowMemoryElement<M>, projection: ContextProjection, maxBytes: number): DurableReply<ContextProjection>`

### ConfirmationView

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：领域确认及其来源，不代表永久授权。
- 类型声明：`interface ConfirmationView { readonly status: 'confirmed' \| 'observed' \| 'derived' \| 'inferred' \| 'invalidated' \| 'revoked'; readonly source: SourceReference; readonly confirmedAt?: number; }`
- `ConfirmationView#confirmedAt` · contract property readonly optional：`number`
- `ConfirmationView#source` · contract property readonly：`SourceReference`
- `ConfirmationView#status` · contract property readonly：`"derived" \| "observed" \| "confirmed" \| "inferred" \| "invalidated" \| "revoked"`

### ContextProjection

- 分类：`type`；声明：`dist/workflow-memory-context.d.ts`
- 职责：当前原生作用域的观察快照；不作为执行权限或模型证明。
- 类型声明：`interface ContextProjection extends MemoryFacts { readonly current: WorkflowContextView; readonly projectionRevision: number; readonly sharedRevision: number; }`
- `ContextProjection#complete` · contract property readonly：`boolean`
- `ContextProjection#current` · contract property readonly：`WorkflowContextView`
- `ContextProjection#memory` · contract property readonly：`readonly MemoryRef[]`
- `ContextProjection#projectionRevision` · contract property readonly：`number`
- `ContextProjection#required` · contract property readonly：`readonly MemoryRef[]`
- `ContextProjection#sharedRevision` · contract property readonly：`number`
- `ContextProjection#text` · contract property readonly：`string`

### ControlAction

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：持久控制请求；恢复控制仅解除暂停，不自动执行 continuation。
- 类型声明：`type ControlAction = 'pause' \| 'resume' \| 'cancel'`

### createWorkflowSlot

- 分类：`function`；声明：`dist/workflow-slots.d.ts`
- 职责：创建不可伪造身份的类型能力；守卫必须是可信同步判断。
- 调用签名：`<T>(id: string, accepts: (value: unknown) => value is T): WorkflowSlot<T>`

### defaultDurableStoreLimits

- 分类：`function`；声明：`dist/durable-contract.d.ts`
- 职责：默认值是可覆盖的初始策略，不是部署硬上限。
- 调用签名：`(): Readonly<DurableStoreLimits>`

### DefinitionPin

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：定义、包及 Codec 清单的精确持久身份。
- 类型声明：`interface DefinitionPin { readonly definitionId: string; readonly version: string; readonly packageId: string; readonly packageDigest: string; readonly schemaVersion: number; readonly codecId: string; readonly codecVersion: number; readonly codecManifestDigest: string; }`
- `DefinitionPin#codecId` · contract property readonly：`string`
- `DefinitionPin#codecManifestDigest` · contract property readonly：`string`
- `DefinitionPin#codecVersion` · contract property readonly：`number`
- `DefinitionPin#definitionId` · contract property readonly：`string`
- `DefinitionPin#packageDigest` · contract property readonly：`string`
- `DefinitionPin#packageId` · contract property readonly：`string`
- `DefinitionPin#schemaVersion` · contract property readonly：`number`
- `DefinitionPin#version` · contract property readonly：`string`

### DueWaitPage

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：有界的到期等待页及不透明游标。
- 类型声明：`interface DueWaitPage { readonly records: readonly DueWaitView[]; readonly complete: boolean; readonly nextCursor?: string; }`
- `DueWaitPage#complete` · contract property readonly：`boolean`
- `DueWaitPage#nextCursor` · contract property readonly optional：`string`
- `DueWaitPage#records` · contract property readonly：`readonly DueWaitView[]`

### DueWaitView

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：到期等待的受信投影；到期页只是观察，不是回调或推进许可。
- 类型声明：`interface DueWaitView { readonly runId: string; readonly waitId: string; readonly dueAt: number; readonly expectedRevision: number; readonly expectedControlRevision: number; }`
- `DueWaitView#dueAt` · contract property readonly：`number`
- `DueWaitView#expectedControlRevision` · contract property readonly：`number`
- `DueWaitView#expectedRevision` · contract property readonly：`number`
- `DueWaitView#runId` · contract property readonly：`string`
- `DueWaitView#waitId` · contract property readonly：`string`

### DurableDeclarationRegistry

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：受信定义的有限声明注册器。
- 类型声明：`interface DurableDeclarationRegistry { child<I, CM extends object, S, O, C extends string>(slot: PersistentChild<I, O>, definition: DurableWorkflowDefinition<I, CM, S, O, C>): void; actor<I, O>(actor: PersistentActor<I, O>): void; region<I, O>(region: PersistentRegion<I, O>): void; slot<T>(slot: PersistentSlot<T>): void; wait<P>(source: WaitSource<P>): void; memory<M extends object>(domain: MemoryDomain<M>): void; operation<I, D, O>(adapter: OperationAdapter<I, D, O>): void; }`
- `DurableDeclarationRegistry#actor` · contract method：`<I, O>(actor: PersistentActor<I, O>) => void`；调用：`<I, O>(actor: PersistentActor<I, O>): void`
- `DurableDeclarationRegistry#child` · contract method：`<I, CM extends object, S, O, C extends string>(slot: PersistentChild<I, O>, definition: DurableWorkflowDefinition<I, CM, S, O, C>) => void`；调用：`<I, CM extends object, S, O, C extends string>(slot: PersistentChild<I, O>, definition: DurableWorkflowDefinition<I, CM, S, O, C>): void`
- `DurableDeclarationRegistry#memory` · contract method：`<M extends object>(domain: MemoryDomain<M>) => void`；调用：`<M extends object>(domain: MemoryDomain<M>): void`
- `DurableDeclarationRegistry#operation` · contract method：`<I, D, O>(adapter: OperationAdapter<I, D, O>) => void`；调用：`<I, D, O>(adapter: OperationAdapter<I, D, O>): void`
- `DurableDeclarationRegistry#region` · contract method：`<I, O>(region: PersistentRegion<I, O>) => void`；调用：`<I, O>(region: PersistentRegion<I, O>): void`
- `DurableDeclarationRegistry#slot` · contract method：`<T>(slot: PersistentSlot<T>) => void`；调用：`<T>(slot: PersistentSlot<T>): void`
- `DurableDeclarationRegistry#wait` · contract method：`<P>(source: WaitSource<P>) => void`；调用：`<P>(source: WaitSource<P>): void`

### DurableErrorCode

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：持久操作的脱敏错误码。
- 类型声明：`type DurableErrorCode = 'INVALID_DEFINITION' \| 'PIN_MISMATCH' \| 'CODEC_INVALID' \| 'BOUND_EXCEEDED' \| 'SCOPE_DENIED' \| 'REVISION_CONFLICT' \| 'OWNER_UNPROVEN' \| 'OWNER_BUSY' \| 'STALE_EPOCH' \| 'CONTROL_STOPPED' \| 'WAIT_MISMATCH' \| 'WAIT_EXPIRED' \| 'CONFLICT_ACTIVE' \| 'STORE_UNADMITTED' \| 'STORE_CORRUPT' \| 'STORE_IO' \| 'STORE_BUSY' \| 'COMMIT_UNKNOWN' \| 'RESTORE_UNPROVEN' \| 'PROVIDER_UNKNOWN' \| 'MODEL_UNKNOWN' \| 'ARTIFACT_STALE' \| 'CLOCK_UNPROVEN' \| 'DEADLINE_EXPIRED' \| 'BUDGET_EXHAUSTED'`

### DurableRebindManifest

- 分类：`execution-support`；声明：`dist/durable-codec.d.ts`
- 职责：只由同步受信声明工厂产生清单；注册器在声明回调退出后立即失效。
- 获取方式：仅 factory / 不可直接 new
- `DurableRebindManifest.declare` · static method：`(build: (registry: DurableDeclarationRegistry) => void) => DurableRebindManifest`；调用：`(build: (registry: DurableDeclarationRegistry) => void): DurableRebindManifest`
- `DurableRebindManifest.definitionDigest` · static method：`<I, M extends object, S, O, C extends string>(definition: DurableWorkflowDefinition<I, M, S, O, C>, limits?: DurableStoreLimits) => DurableReply<string>`；调用：`<I, M extends object, S, O, C extends string>(definition: DurableWorkflowDefinition<I, M, S, O, C>, limits?: DurableStoreLimits): DurableReply<string>`

### DurableReply

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：持久操作的接纳、拒绝或不确定结果。
- 类型声明：`type DurableReply<T> = Readonly<{ kind: 'accepted'; value: T; }> \| Readonly<{ kind: 'rejected' \| 'unknown'; code: DurableErrorCode; }>`
- `DurableReply#kind` · contract property：`"unknown" \| "accepted" \| "rejected"`

### DurableResultView

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：当前受信 Run 状态及已验证的持久业务结果；非终态没有业务结果。
- 类型声明：`interface DurableResultView<O> { readonly run: RunView; readonly outcome?: StandardWorkflowOutcome<O>; readonly resultRevision?: number; }`
- `DurableResultView#outcome` · contract property readonly optional：`StandardWorkflowOutcome<O>`
- `DurableResultView#resultRevision` · contract property readonly optional：`number`
- `DurableResultView#run` · contract property readonly：`RunView`

### DurableStoreLimits

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：可配置的客户端存储及运行资源边界。
- 类型声明：`interface DurableStoreLimits { readonly maxRecordBytes: number; readonly maxCheckpointBytes: number; readonly maxLocalMemoryBytes: number; readonly maxReturnItems: number; readonly maxExaminedItems: number; readonly maxRuns: number; readonly maxMemoryRecords: number; readonly maxOccurrencesPerRun: number; readonly maxWaitsPerRun: number; readonly maxOperationsPerRun: number; readonly maxDependencyVertices: number; readonly maxDependencyEdges: number; readonly maxDepth: number; readonly maxJsonItems: number; readonly maxKeyBytes: number; readonly maxPayloadBytes: number; readonly maxPhysicalBytes: number; readonly busyTimeoutMs: number; readonly activeSliceMs: number; readonly maxSafeRetries: number; readonly localOperationMs: number; readonly pageOperationMs: number; readonly maintenanceMs: number; readonly observationMs: number; readonly maxObservationsPerOperation: number; readonly maxStageSubjects: number; readonly maxManagedFiles: number; readonly maxRetainedBackups: number; readonly maxReconcileSubjectsPerCall: number; }`
- `DurableStoreLimits#activeSliceMs` · contract property readonly：`number`
- `DurableStoreLimits#busyTimeoutMs` · contract property readonly：`number`
- `DurableStoreLimits#localOperationMs` · contract property readonly：`number`
- `DurableStoreLimits#maintenanceMs` · contract property readonly：`number`
- `DurableStoreLimits#maxCheckpointBytes` · contract property readonly：`number`
- `DurableStoreLimits#maxDependencyEdges` · contract property readonly：`number`
- `DurableStoreLimits#maxDependencyVertices` · contract property readonly：`number`
- `DurableStoreLimits#maxDepth` · contract property readonly：`number`
- `DurableStoreLimits#maxExaminedItems` · contract property readonly：`number`
- `DurableStoreLimits#maxJsonItems` · contract property readonly：`number`
- `DurableStoreLimits#maxKeyBytes` · contract property readonly：`number`
- `DurableStoreLimits#maxLocalMemoryBytes` · contract property readonly：`number`
- `DurableStoreLimits#maxManagedFiles` · contract property readonly：`number`
- `DurableStoreLimits#maxMemoryRecords` · contract property readonly：`number`
- `DurableStoreLimits#maxObservationsPerOperation` · contract property readonly：`number`
- `DurableStoreLimits#maxOccurrencesPerRun` · contract property readonly：`number`
- `DurableStoreLimits#maxOperationsPerRun` · contract property readonly：`number`
- `DurableStoreLimits#maxPayloadBytes` · contract property readonly：`number`
- `DurableStoreLimits#maxPhysicalBytes` · contract property readonly：`number`
- `DurableStoreLimits#maxReconcileSubjectsPerCall` · contract property readonly：`number`
- `DurableStoreLimits#maxRecordBytes` · contract property readonly：`number`
- `DurableStoreLimits#maxRetainedBackups` · contract property readonly：`number`
- `DurableStoreLimits#maxReturnItems` · contract property readonly：`number`
- `DurableStoreLimits#maxRuns` · contract property readonly：`number`
- `DurableStoreLimits#maxSafeRetries` · contract property readonly：`number`
- `DurableStoreLimits#maxStageSubjects` · contract property readonly：`number`
- `DurableStoreLimits#maxWaitsPerRun` · contract property readonly：`number`
- `DurableStoreLimits#observationMs` · contract property readonly：`number`
- `DurableStoreLimits#pageOperationMs` · contract property readonly：`number`

### DurableValueCodec

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：可信业务值的类型化编码与解码。
- 类型声明：`interface DurableValueCodec<T> { readonly id: string; readonly version: number; encode(value: T): StandardJsonValue; decode(encoded: StandardJsonValue): DurableReply<T>; }`
- `DurableValueCodec#decode` · contract method：`(encoded: StandardJsonValue) => DurableReply<T>`；调用：`(encoded: StandardJsonValue): DurableReply<T>`
- `DurableValueCodec#encode` · contract method：`(value: T) => StandardJsonValue`；调用：`(value: T): StandardJsonValue`
- `DurableValueCodec#id` · contract property readonly：`string`
- `DurableValueCodec#version` · contract property readonly：`number`

### DurableWorkflowDefinition

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：可信持久 Workflow 的类型化定义与声明合同。
- 类型声明：`interface DurableWorkflowDefinition<I, M extends object, S, O, C extends string> { readonly pin: DefinitionPin; readonly input: DurableValueCodec<I>; readonly state: DurableValueCodec<S>; readonly output: DurableValueCodec<O>; readonly memory: MemoryFields<M>; readonly manifest: DurableRebindManifest; readonly limits: WorkflowLimits; readonly durableLimits?: Readonly<Partial<DurableStoreLimits>>; readonly control: () => WorkflowControlOptions; readonly completion: WorkflowCompletionPolicy<O>; readonly initialize: (input: I) => Readonly<{ next: C; state: S; }>; readonly continuations: Readonly<Record<C, StepHandler<M, S, O, C>>>; readonly operationRecovery?: Readonly<Partial<Record<C, Readonly<{ slot: string; resume: C; }>>>>; }`
- `DurableWorkflowDefinition#completion` · contract property readonly：`WorkflowCompletionPolicy<O>`
- `DurableWorkflowDefinition#continuations` · contract property readonly：`Readonly<Record<C, StepHandler<M, S, O, C>>>`
- `DurableWorkflowDefinition#control` · contract callback readonly：`() => WorkflowControlOptions`；调用：`(): WorkflowControlOptions`
- `DurableWorkflowDefinition#durableLimits` · contract property readonly optional：`Readonly<Partial<DurableStoreLimits>>`
- `DurableWorkflowDefinition#initialize` · contract callback readonly：`(input: I) => Readonly<{ next: C; state: S; }>`；调用：`(input: I): Readonly<{ next: C; state: S; }>`
- `DurableWorkflowDefinition#input` · contract property readonly：`DurableValueCodec<I>`
- `DurableWorkflowDefinition#limits` · contract property readonly：`WorkflowLimits`
- `DurableWorkflowDefinition#manifest` · contract property readonly：`DurableRebindManifest`
- `DurableWorkflowDefinition#memory` · contract property readonly：`MemoryFields<M>`
- `DurableWorkflowDefinition#operationRecovery` · contract property readonly optional：`Readonly<Partial<Record<C, Readonly<{ slot: string; resume: C; }>>>>`
- `DurableWorkflowDefinition#output` · contract property readonly：`DurableValueCodec<O>`
- `DurableWorkflowDefinition#pin` · contract property readonly：`DefinitionPin`
- `DurableWorkflowDefinition#state` · contract property readonly：`DurableValueCodec<S>`

### DurableWorkflowElement

- 分类：`standard-element`；声明：`dist/durable-workflow.d.ts`
- 职责：受信定义绑定的持久 Workflow 入口。创建、推进、结果读取分别受当前授权及持久证明约束。
- 获取方式：仅 factory / 不可直接 new
- `DurableWorkflowElement#acknowledgeResult` · instance method：`(runId: string, resultRevision: number) => DurableReply<RunView>`；调用：`(runId: string, resultRevision: number): DurableReply<RunView>`
- `DurableWorkflowElement#acknowledgeWaitPublication` · instance method：`(runId: string, waitId: string, expectedRevision: number) => DurableReply<void>`；调用：`(runId: string, waitId: string, expectedRevision: number): DurableReply<void>`
- `DurableWorkflowElement#listPendingWaits` · instance method：`(runId: string, limit: number, cursor?: string) => DurableReply<Readonly<{ records: readonly PendingWaitView[]; complete: boolean; nextCursor?: string; }>>`；调用：`(runId: string, limit: number, cursor?: string): DurableReply<Readonly<{ records: readonly PendingWaitView[]; complete: boolean; nextCursor?: string; }>>`
- `DurableWorkflowElement#pendingWait` · instance method：`(runId: string, waitId: string) => DurableReply<PendingWaitView>`；调用：`(runId: string, waitId: string): DurableReply<PendingWaitView>`
- `DurableWorkflowElement#readResult` · instance method：`(runId: string) => DurableReply<DurableResultView<O>>`；调用：`(runId: string): DurableReply<DurableResultView<O>>`
- `DurableWorkflowElement#resolveWait` · instance method：`(runId: string, event: WaitEvent) => Promise<DurableReply<RunView>>`；调用：`(runId: string, event: WaitEvent): Promise<DurableReply<RunView>>`
- `DurableWorkflowElement#resume` · instance method：`(runId: string, expectedRevision: number) => Promise<DurableReply<RunView>>`；调用：`(runId: string, expectedRevision: number): Promise<DurableReply<RunView>>`
- `DurableWorkflowElement#start` · instance method：`(requestKey: string, input: I, limits?: Readonly<Partial<DurableStoreLimits>>) => Promise<DurableReply<RunView>>`；调用：`(requestKey: string, input: I, limits?: Readonly<Partial<DurableStoreLimits>>): Promise<DurableReply<RunView>>`

### EffectiveStorePolicy

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：当前客户端配置的版本、摘要及完整限额。
- 类型声明：`interface EffectiveStorePolicy { readonly revision: number; readonly digest: string; readonly limits: Readonly<DurableStoreLimits>; }`
- `EffectiveStorePolicy#digest` · contract property readonly：`string`
- `EffectiveStorePolicy#limits` · contract property readonly：`Readonly<DurableStoreLimits>`
- `EffectiveStorePolicy#revision` · contract property readonly：`number`

### executeDurableOperation

- 分类：`function`；声明：`dist/durable-operation.d.ts`
- 职责：仅实际已接纳持久根作用域可调度原始外部操作；必须先持久化意图并权威读回。
- 调用签名：`<I, D, O>(root: NativeWorkflowContext, operationSlot: string, input: I, adapter: OperationAdapter<I, D, O>): Promise<StandardWorkflowOutcome<O>>`

### ExecutionFlowRecord

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：执行流结构记录，不包含原始业务值。
- 类型声明：`type ExecutionFlowRecord = Readonly<{ runId: string; scopeId: string; seq: number; factRevision: number; parentScopeId?: string; planRevision?: number; metadata: StandardJsonValue; }> & (Readonly<{ kind: 'scope'; phase: 'open' \| 'stopping' \| 'candidate' \| 'closed'; }> \| Readonly<{ kind: 'node'; phase: 'pre-reject' \| 'enter' \| 'skip' \| 'actual' \| 'candidate' \| 'disposition' \| 'invalidate'; }> \| Readonly<{ kind: 'region'; phase: 'initial' \| 'candidate' \| 'proposal-rejected' \| 'committed' \| 'feedback' \| 'revalidate' \| 'complete'; }> \| Readonly<{ kind: 'model'; phase: 'not-needed' \| 'unavailable' \| 'selected' \| 'retry' \| 'fallback' \| 'result'; }> \| Readonly<{ kind: 'actor'; phase: 'actual'; }> \| Readonly<{ kind: 'evidence'; phase: 'failed'; }> \| Readonly<{ kind: 'decision'; phase: 'selected' \| 'tool-proposed' \| 'tool-actual' \| 'verification' \| 'feedback'; }>)`
- `ExecutionFlowRecord#factRevision` · contract property：`number`
- `ExecutionFlowRecord#kind` · contract property：`"model" \| "scope" \| "node" \| "region" \| "actor" \| "evidence" \| "decision"`
- `ExecutionFlowRecord#metadata` · contract property：`StandardJsonValue`
- `ExecutionFlowRecord#parentScopeId` · contract property optional：`string`
- `ExecutionFlowRecord#phase` · contract property：`"selected" \| "tool-proposed" \| "tool-actual" \| "verification" \| "feedback" \| "not-needed" \| "unavailable" \| "initial" \| "failed" \| "complete" \| "result" \| "open" \| "stopping" \| "candidate" \| "closed" \| "pre-reject" \| "enter" \| "skip" \| "actual" \| "disposition" \| "invalidate" \| "proposal-rejected" \| "committed" \| "revalidate" \| "retry" \| "fallback"`
- `ExecutionFlowRecord#planRevision` · contract property optional：`number`
- `ExecutionFlowRecord#runId` · contract property：`string`
- `ExecutionFlowRecord#scopeId` · contract property：`string`
- `ExecutionFlowRecord#seq` · contract property：`number`

### ExecutionFlowSnapshot

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：可选记录的完整性，不代表业务成功。
- 类型声明：`interface ExecutionFlowSnapshot { readonly status: 'disabled' \| 'incomplete' \| 'complete'; readonly records: readonly ExecutionFlowRecord[]; }`
- `ExecutionFlowSnapshot#records` · contract property readonly：`readonly ExecutionFlowRecord[]`
- `ExecutionFlowSnapshot#status` · contract property readonly：`"complete" \| "incomplete" \| "disabled"`

### ExternalWorkflowElement

- 分类：`standard-element`；声明：`dist/standard-external-workflow.d.ts`
- 职责：父任务拥有外部调用；无自动重试或分布式共享预算。 仅接纳真实关联响应及调用方已验证的结果。
- 获取方式：public constructor / new
- 构造声明：`(identity: WorkflowIdentity, transport: WorkflowTransport): ExternalWorkflowElement`
- `ExternalWorkflowElement#invoke` · instance method：`(root: NativeWorkflowContext, input: StandardJsonValue, current: () => boolean, verify: (value: StandardJsonValue, reply: WorkflowReply) => boolean) => Promise<StandardWorkflowOutcome<StandardJsonValue>>`；调用：`(root: NativeWorkflowContext, input: StandardJsonValue, current: () => boolean, verify: (value: StandardJsonValue, reply: WorkflowReply) => boolean): Promise<StandardWorkflowOutcome<StandardJsonValue>>`

### generateMemoryModel

- 分类：`function`；声明：`dist/model.d.ts`
- 职责：受控记忆模型调用复用现有单轮传输；未封印的结果不会被自动重放。
- 调用签名：`(root: NativeWorkflowContext, model: ModelElement, prepared: PreparedMemoryModelHandle): Promise<StandardWorkflowOutcome<ModelTurn>>`

### httpWorkflowTransport

- 分类：`function`；声明：`dist/standard-workflow-http.d.ts`
- 职责：HTTP 传输；凭据由可信宿主提供，不属于 Workflow 证据。
- 调用签名：`(http: HttpElement, url: string, headers?: Readonly<Record<string, string>> \| undefined): WorkflowTransport`

### KnownStoreIdentity

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：外部可信连续性校验所使用的精确存储身份。
- 类型声明：`interface KnownStoreIdentity { readonly storeId: string; readonly namespace: string; readonly path: string; readonly generation: number; readonly manifestDigest: string; readonly policyRevision: number; readonly policyDigest: string; }`
- `KnownStoreIdentity#generation` · contract property readonly：`number`
- `KnownStoreIdentity#manifestDigest` · contract property readonly：`string`
- `KnownStoreIdentity#namespace` · contract property readonly：`string`
- `KnownStoreIdentity#path` · contract property readonly：`string`
- `KnownStoreIdentity#policyDigest` · contract property readonly：`string`
- `KnownStoreIdentity#policyRevision` · contract property readonly：`number`
- `KnownStoreIdentity#storeId` · contract property readonly：`string`

### MemoryCandidate

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：尚待领域确认的类型化记忆候选。
- 类型声明：`interface MemoryCandidate<T> { readonly value: T; readonly origin: 'user' \| 'authority' \| 'derived' \| 'inferred'; readonly sources: readonly MemoryRef[]; readonly provenance: readonly SourceReference[]; readonly validUntil?: number; }`
- `MemoryCandidate#origin` · contract property readonly：`"user" \| "authority" \| "derived" \| "inferred"`
- `MemoryCandidate#provenance` · contract property readonly：`readonly SourceReference[]`
- `MemoryCandidate#sources` · contract property readonly：`readonly MemoryRef[]`
- `MemoryCandidate#validUntil` · contract property readonly optional：`number`
- `MemoryCandidate#value` · contract property readonly：`T`

### MemoryDomain

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：在受信应用组合阶段注册的记忆领域。
- 类型声明：`interface MemoryDomain<M extends object> { readonly id: string; readonly pin: string; readonly fields: MemoryFields<M>; }`
- `MemoryDomain#fields` · contract property readonly：`MemoryFields<M>`
- `MemoryDomain#id` · contract property readonly：`string`
- `MemoryDomain#pin` · contract property readonly：`string`

### MemoryField

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：受信字段的编码、作用域、保留期与确认规则。
- 类型声明：`interface MemoryField<T> { readonly codec: DurableValueCodec<T>; readonly scopes: readonly MemoryScopeKind[]; readonly maxEntries: number; readonly retentionMs: number; readonly confirm: (candidate: MemoryCandidate<T>) => DurableReply<Readonly<{ value: T; confirmation: ConfirmationView; }>>; }`
- `MemoryField#codec` · contract property readonly：`DurableValueCodec<T>`
- `MemoryField#confirm` · contract callback readonly：`(candidate: MemoryCandidate<T>) => DurableReply<Readonly<{ value: T; confirmation: ConfirmationView; }>>`；调用：`(candidate: MemoryCandidate<T>): DurableReply<Readonly<{ value: T; confirmation: ConfirmationView; }>>`
- `MemoryField#maxEntries` · contract property readonly：`number`
- `MemoryField#retentionMs` · contract property readonly：`number`
- `MemoryField#scopes` · contract property readonly：`readonly MemoryScopeKind[]`

### MemoryFields

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：领域记忆字段与值类型映射。
- 类型声明：`type MemoryFields<M extends object> = { readonly [K in keyof M]: MemoryField<M[K]>; }`

### MemoryMetadata

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：经授权的记忆元数据，不包含业务值。
- 类型声明：`interface MemoryMetadata { readonly ref: MemoryRef; readonly status: ConfirmationView['status']; readonly provenance: readonly SourceReference[]; readonly confirmations: readonly ConfirmationView[]; readonly retentionUntil: number; readonly validUntil?: number; }`
- `MemoryMetadata#confirmations` · contract property readonly：`readonly ConfirmationView[]`
- `MemoryMetadata#provenance` · contract property readonly：`readonly SourceReference[]`
- `MemoryMetadata#ref` · contract property readonly：`MemoryRef`
- `MemoryMetadata#retentionUntil` · contract property readonly：`number`
- `MemoryMetadata#status` · contract property readonly：`"derived" \| "observed" \| "confirmed" \| "inferred" \| "invalidated" \| "revoked"`
- `MemoryMetadata#validUntil` · contract property readonly optional：`number`

### MemoryPage

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：有界查询记录、检查计数及完成状态。
- 类型声明：`interface MemoryPage<T> { readonly records: readonly MemoryRecord<T>[]; readonly examined: number; readonly complete: boolean; readonly nextCursor?: string; }`
- `MemoryPage#complete` · contract property readonly：`boolean`
- `MemoryPage#examined` · contract property readonly：`number`
- `MemoryPage#nextCursor` · contract property readonly optional：`string`
- `MemoryPage#records` · contract property readonly：`readonly MemoryRecord<T>[]`

### MemoryQuery

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：有界记忆查询及连接游标。
- 类型声明：`interface MemoryQuery { readonly scope: MemoryScope; readonly limit: number; readonly maxExamined: number; readonly cursor?: string; }`
- `MemoryQuery#cursor` · contract property readonly optional：`string`
- `MemoryQuery#limit` · contract property readonly：`number`
- `MemoryQuery#maxExamined` · contract property readonly：`number`
- `MemoryQuery#scope` · contract property readonly：`MemoryScope`

### MemoryRecord

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：带精确引用、来源及状态的类型化业务记忆。
- 类型声明：`interface MemoryRecord<T> { readonly ref: MemoryRef; readonly value: T; readonly status: 'confirmed' \| 'observed' \| 'derived' \| 'inferred'; readonly sources: readonly MemoryRef[]; readonly provenance: readonly SourceReference[]; readonly validUntil?: number; }`
- `MemoryRecord#provenance` · contract property readonly：`readonly SourceReference[]`
- `MemoryRecord#ref` · contract property readonly：`MemoryRef`
- `MemoryRecord#sources` · contract property readonly：`readonly MemoryRef[]`
- `MemoryRecord#status` · contract property readonly：`"derived" \| "observed" \| "confirmed" \| "inferred"`
- `MemoryRecord#validUntil` · contract property readonly optional：`number`
- `MemoryRecord#value` · contract property readonly：`T`

### MemoryRef

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：记忆的精确领域、编码、作用域、位置及修订引用。
- 类型声明：`interface MemoryRef { readonly id: string; readonly revision: number; readonly scope: MemoryScope; readonly fieldKey: string; readonly domainId: string; readonly domainPin: string; readonly codecId: string; readonly codecVersion: number; readonly location: Readonly<{ kind: 'local'; runId: string; definitionId: string; } \| { kind: 'shared'; }>; }`
- `MemoryRef#codecId` · contract property readonly：`string`
- `MemoryRef#codecVersion` · contract property readonly：`number`
- `MemoryRef#domainId` · contract property readonly：`string`
- `MemoryRef#domainPin` · contract property readonly：`string`
- `MemoryRef#fieldKey` · contract property readonly：`string`
- `MemoryRef#id` · contract property readonly：`string`
- `MemoryRef#location` · contract property readonly：`Readonly<{ kind: "local"; runId: string; definitionId: string; } \| { kind: "shared"; }>`
- `MemoryRef#revision` · contract property readonly：`number`
- `MemoryRef#scope` · contract property readonly：`MemoryScope`

### MemoryScope

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：领域授权所使用的明确作用域身份。
- 类型声明：`interface MemoryScope { readonly kind: MemoryScopeKind; readonly id: string; }`
- `MemoryScope#id` · contract property readonly：`string`
- `MemoryScope#kind` · contract property readonly：`MemoryScopeKind`

### MemoryScopeKind

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：持久记忆及任务授权的作用域种类.
- 类型声明：`type MemoryScopeKind = 'step' \| 'workflow' \| 'task' \| 'session' \| 'user' \| 'app'`

### MemorySelection

- 分类：`type`；声明：`dist/workflow-memory-context.d.ts`
- 职责：领域声明必需引用和有序可选候选。
- 类型声明：`interface MemorySelection { readonly required: readonly MemoryRef[]; readonly optional: readonly MemoryRef[]; }`
- `MemorySelection#optional` · contract property readonly：`readonly MemoryRef[]`
- `MemorySelection#required` · contract property readonly：`readonly MemoryRef[]`

### ModelElement

- 分类：`standard-element`；声明：`dist/model.d.ts`
- 职责：受控单轮原生模型 Element；不自动执行工具、不持久化、不重试。
- 获取方式：public constructor / new
- 构造声明：`(profile: ModelProfile): ModelElement`
- `ModelElement#generate` · instance method：`(root: NativeWorkflowContext, request: ModelRequest) => Promise<Outcome<ModelTurn>>`；调用：`(root: NativeWorkflowContext, request: ModelRequest): Promise<StandardWorkflowOutcome<ModelTurn>>`

### ModelProfile

- 分类：`type`；声明：`dist/model-contract.d.ts`
- 职责：可信调用方显式声明协议、模型、认证来源、能力和有限传输上限。
- 类型声明：`interface ModelProfile { readonly id: string; readonly protocol: 'openai-chat' \| 'anthropic-messages'; readonly endpoint: string; readonly model: string; readonly credential: () => string \| Promise<string>; readonly thinking?: 'disabled'; readonly tokenField?: 'max_tokens' \| 'max_completion_tokens'; readonly anthropicVersion?: string; readonly features: Readonly<{ tools: boolean; jsonSchema: boolean; toolsWithJsonSchema: boolean; }>; readonly limits: Readonly<{ requestBytes: number; responseBytes: number; maxOutputTokens: number; timeoutMs: number; }>; }`
- `ModelProfile#anthropicVersion` · contract property readonly optional：`string`
- `ModelProfile#credential` · contract callback readonly：`() => string \| Promise<string>`；调用：`(): string \| Promise<string>`
- `ModelProfile#endpoint` · contract property readonly：`string`
- `ModelProfile#features` · contract property readonly：`Readonly<{ tools: boolean; jsonSchema: boolean; toolsWithJsonSchema: boolean; }>`
- `ModelProfile#id` · contract property readonly：`string`
- `ModelProfile#limits` · contract property readonly：`Readonly<{ requestBytes: number; responseBytes: number; maxOutputTokens: number; timeoutMs: number; }>`
- `ModelProfile#model` · contract property readonly：`string`
- `ModelProfile#protocol` · contract property readonly：`"openai-chat" \| "anthropic-messages"`
- `ModelProfile#thinking` · contract property readonly optional：`"disabled"`
- `ModelProfile#tokenField` · contract property readonly optional：`"max_tokens" \| "max_completion_tokens"`

### ModelRequest

- 分类：`type`；声明：`dist/model-contract.d.ts`
- 职责：单轮请求；显式续接、重试或 fallback，不自动执行工具。
- 类型声明：`interface ModelRequest { readonly system: string; readonly input: readonly (Readonly<{ role: 'user'; text: string; }> \| Readonly<{ role: 'assistant'; turn: ModelTurn; }> \| Readonly<{ role: 'tool-results'; results: readonly ModelToolResult[]; }>)[]; readonly tools: readonly ModelToolDescription[]; readonly output: Readonly<{ kind: 'text'; } \| { kind: 'json'; strict: false; } \| { kind: 'json'; strict: true; schema: J; }>; readonly maxOutputTokens: number; readonly requestKey: string; readonly action: 'initial' \| 'retry' \| 'fallback' \| 'continue'; readonly reason: string; }`
- `ModelRequest#action` · contract property readonly：`"initial" \| "retry" \| "fallback" \| "continue"`
- `ModelRequest#input` · contract property readonly：`readonly (Readonly<{ role: "user"; text: string; }> \| Readonly<{ role: "assistant"; turn: ModelTurn; }> \| Readonly<{ role: "tool-results"; results: readonly ModelToolResult[]; }>)[]`
- `ModelRequest#maxOutputTokens` · contract property readonly：`number`
- `ModelRequest#output` · contract property readonly：`Readonly<{ kind: "text"; } \| { kind: "json"; strict: false; } \| { kind: "json"; strict: true; schema: J; }>`
- `ModelRequest#reason` · contract property readonly：`string`
- `ModelRequest#requestKey` · contract property readonly：`string`
- `ModelRequest#system` · contract property readonly：`string`
- `ModelRequest#tools` · contract property readonly：`readonly ModelToolDescription[]`

### ModelToolCall

- 分类：`type`；声明：`dist/model-contract.d.ts`
- 职责：真实模型响应中的有限工具候选。
- 类型声明：`interface ModelToolCall { readonly id: string; readonly name: string; readonly input: J; }`
- `ModelToolCall#id` · contract property readonly：`string`
- `ModelToolCall#input` · contract property readonly：`J`
- `ModelToolCall#name` · contract property readonly：`string`

### ModelToolDescription

- 分类：`type`；声明：`dist/model-contract.d.ts`
- 职责：模型可提出的工具描述，不是执行注册表。
- 类型声明：`interface ModelToolDescription { readonly name: string; readonly description: string; readonly inputSchema: J; }`
- `ModelToolDescription#description` · contract property readonly：`string`
- `ModelToolDescription#inputSchema` · contract property readonly：`J`
- `ModelToolDescription#name` · contract property readonly：`string`

### ModelToolResult

- 分类：`type`；声明：`dist/model-contract.d.ts`
- 职责：调用方实际执行后提供的结果，与原始工具 ID 对应。
- 类型声明：`interface ModelToolResult { readonly callId: string; readonly value: J; readonly error: boolean; }`
- `ModelToolResult#callId` · contract property readonly：`string`
- `ModelToolResult#error` · contract property readonly：`boolean`
- `ModelToolResult#value` · contract property readonly：`J`

### ModelTurn

- 分类：`type`；声明：`dist/model-contract.d.ts`
- 职责：SDK 已接纳的一轮模型结果，不等价于业务授权。
- 类型声明：`interface ModelTurn { readonly requestId: string; readonly attempt: number; readonly text: string; readonly json?: J; readonly calls: readonly ModelToolCall[]; readonly usage: ModelUsage; }`
- `ModelTurn#attempt` · contract property readonly：`number`
- `ModelTurn#calls` · contract property readonly：`readonly ModelToolCall[]`
- `ModelTurn#json` · contract property readonly optional：`J`
- `ModelTurn#requestId` · contract property readonly：`string`
- `ModelTurn#text` · contract property readonly：`string`
- `ModelTurn#usage` · contract property readonly：`ModelUsage`

### ModelUsage

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：模型使用量保留已观察、估计和未知的区别。
- 类型声明：`interface ModelUsage { readonly input: number \| null; readonly output: number \| null; readonly total: number \| null; readonly kind: 'observed' \| 'estimated' \| 'unavailable'; }`
- `ModelUsage#input` · contract property readonly：`number \| null`
- `ModelUsage#kind` · contract property readonly：`"unavailable" \| "observed" \| "estimated"`
- `ModelUsage#output` · contract property readonly：`number \| null`
- `ModelUsage#total` · contract property readonly：`number \| null`

### NativeWorkflowContext

- 分类：`execution-support`；声明：`dist/native-workflow-composition.d.ts`
- 职责：Standard 层的执行上下文仅组合原生回调，不是动态任务图解释器。
- 获取方式：SDK 回调借用 / 不自行构造
- 构造声明：`(budget: RootBudget, ancestors: readonly AncestorLimit[], depth: number): NativeWorkflowContext`
- `NativeWorkflowContext#child` · instance method：`<T>(maxDescendantDepth: number, action: WorkflowHandler<T>) => Promise<Result<T>>`；调用：`<T>(maxDescendantDepth: number, action: WorkflowHandler<T>): Promise<Result<T>>`
- `NativeWorkflowContext#depth` · instance property readonly：`number`
- `NativeWorkflowContext#invoke` · instance method：`<T>(action: () => T \| Promise<T>) => Promise<Result<T>>`；调用：`<T>(action: () => T \| Promise<T>): Promise<Result<T>>`
- `NativeWorkflowContext#invokeOutcome` · instance method：`<T>(action: () => Result<T> \| Promise<Result<T>>) => Promise<Result<T>>`；调用：`<T>(action: () => Result<T> \| Promise<Result<T>>): Promise<Result<T>>`
- `NativeWorkflowContext#leaf` · instance method：`<T>(options: { readonly start?: () => void \| Promise<void>; readonly run: () => Result<T> \| Promise<Result<T>>; readonly end?: () => void \| Promise<void>; }) => Promise<Result<T>>`；调用：`<T>(options: { readonly start?: () => void \| Promise<void>; readonly run: () => Result<T> \| Promise<Result<T>>; readonly end?: () => void \| Promise<void>; }): Promise<Result<T>>`
- `NativeWorkflowContext#node` · instance method：`<I, O>(definition: WorkflowNode<I, O>, input: I, options: WorkflowNodeOptions) => Promise<Result<O>>`；调用：`<I, O>(definition: WorkflowNode<I, O>, input: I, options: WorkflowNodeOptions): Promise<Result<O>>`
- `NativeWorkflowContext#recordDecision` · instance method：`(input: Readonly<{ rule: string; version: string; applicability: string; selected: string; reason: string; domain?: string; package?: string; strategy?: string; verification?: "authority-readback" \| "app-assertion" \| "model-assessment" \| "unknown"; feedback?: string; domainVersion?: string; packageVersion?: string; strategyVersion?: string; workflowRef?: string; factsRef?: string; resultRef?: string; guardRef?: string; validityRef?: string; phase?: "selected" \| "tool-proposed" \| "tool-actual" \| "verification" \| "feedback"; occurrenceRef?: string; requestRef?: string; decisionRef?: string; outcomeStatus?: string; planRevision?: number; hostCostRef?: string; }>) => Result<number \| undefined>`；调用：`(input: Readonly<{ rule: string; version: string; applicability: string; selected: string; reason: string; domain?: string; package?: string; strategy?: string; verification?: "authority-readback" \| "app-assertion" \| "model-assessment" \| "unknown"; feedback?: string; domainVersion?: string; packageVersion?: string; strategyVersion?: string; workflowRef?: string; factsRef?: string; resultRef?: string; guardRef?: string; validityRef?: string; phase?: "selected" \| "tool-proposed" \| "tool-actual" \| "verification" \| "feedback"; occurrenceRef?: string; requestRef?: string; decisionRef?: string; outcomeStatus?: string; planRevision?: number; hostCostRef?: string; }>): Result<number \| undefined>`
- `NativeWorkflowContext#recordModelDecision` · instance method：`(reason: string, action: "not-needed" \| "unavailable") => Result<void>`；调用：`(reason: string, action: "not-needed" \| "unavailable"): Result<void>`
- `NativeWorkflowContext#remaining` · instance method：`() => Readonly<{ calls: number; steps: number; maxDescendantDepth: number; }>`；调用：`(): Readonly<{ calls: number; steps: number; maxDescendantDepth: number; }>`
- `NativeWorkflowContext#runId` · instance property：`string`
- `NativeWorkflowContext#scopeId` · instance property：`string`
- `NativeWorkflowContext#signal` · instance property：`AbortSignal`
- `NativeWorkflowContext#work` · instance method：`<T>(units: number, action: () => Result<T> \| Promise<Result<T>>) => Promise<Result<T>>`；调用：`<T>(units: number, action: () => Result<T> \| Promise<Result<T>>): Promise<Result<T>>`

### OperationAdapter

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：可信注册的外部操作、原始读回和分类合同；不授予外部授权。
- 类型声明：`interface OperationAdapter<I, D, O> { readonly providerId: string; readonly adapterId: string; readonly adapterPin: string; readonly resourceNamespace: (input: I) => string; readonly input: DurableValueCodec<I>; readonly descriptor: DurableValueCodec<D>; readonly output: DurableValueCodec<O>; readonly makeReadback: (ref: OperationRef, input: I) => D; readonly replay: 'never' \| 'verified-not-committed-same-id'; readonly resourceKey: (input: I) => string; readonly dispatch: (ref: OperationRef, input: I, signal: AbortSignal) => Promise<StandardWorkflowOutcome<O>>; readonly readback: (original: OperationReadback<D>, signal: AbortSignal) => Promise<StandardWorkflowOutcome<O>>; readonly classify: (original: OperationReadback<D>, outcome: StandardWorkflowOutcome<O>) => DurableReply<OperationObservation>; }`
- `OperationAdapter#adapterId` · contract property readonly：`string`
- `OperationAdapter#adapterPin` · contract property readonly：`string`
- `OperationAdapter#classify` · contract callback readonly：`(original: OperationReadback<D>, outcome: StandardWorkflowOutcome<O>) => DurableReply<OperationObservation>`；调用：`(original: OperationReadback<D>, outcome: StandardWorkflowOutcome<O>): DurableReply<OperationObservation>`
- `OperationAdapter#descriptor` · contract property readonly：`DurableValueCodec<D>`
- `OperationAdapter#dispatch` · contract callback readonly：`(ref: OperationRef, input: I, signal: AbortSignal) => Promise<StandardWorkflowOutcome<O>>`；调用：`(ref: OperationRef, input: I, signal: AbortSignal): Promise<StandardWorkflowOutcome<O>>`
- `OperationAdapter#input` · contract property readonly：`DurableValueCodec<I>`
- `OperationAdapter#makeReadback` · contract callback readonly：`(ref: OperationRef, input: I) => D`；调用：`(ref: OperationRef, input: I): D`
- `OperationAdapter#output` · contract property readonly：`DurableValueCodec<O>`
- `OperationAdapter#providerId` · contract property readonly：`string`
- `OperationAdapter#readback` · contract callback readonly：`(original: OperationReadback<D>, signal: AbortSignal) => Promise<StandardWorkflowOutcome<O>>`；调用：`(original: OperationReadback<D>, signal: AbortSignal): Promise<StandardWorkflowOutcome<O>>`
- `OperationAdapter#replay` · contract property readonly：`"never" \| "verified-not-committed-same-id"`
- `OperationAdapter#resourceKey` · contract callback readonly：`(input: I) => string`；调用：`(input: I): string`
- `OperationAdapter#resourceNamespace` · contract callback readonly：`(input: I) => string`；调用：`(input: I): string`

### OperationObservation

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：仅由真实原始 Provider 权威证明得到的观察分类。
- 类型声明：`type OperationObservation = Readonly<{ kind: 'committed' \| 'authoritative-no-effect' \| 'definitively-never-committed'; operationId: string; receiptRef: string; }> \| Readonly<{ kind: 'unknown'; operationId: string; code: DurableErrorCode; }>`
- `OperationObservation#kind` · contract property：`"unknown" \| "committed" \| "authoritative-no-effect" \| "definitively-never-committed"`
- `OperationObservation#operationId` · contract property：`string`

### OperationReadback

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：受信 Adapter 使用的原始身份与类型化描述符。
- 类型声明：`interface OperationReadback<D> { readonly original: OperationRef; readonly descriptor: D; }`
- `OperationReadback#descriptor` · contract property readonly：`D`
- `OperationReadback#original` · contract property readonly：`OperationRef`

### OperationRef

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：跨 incarnation 保持同一逻辑操作身份与资源冲突键。
- 类型声明：`interface OperationRef { readonly operationId: string; readonly providerId: string; readonly resourceNamespace: string; readonly inputDigest: string; readonly resourceKey: string; readonly operationSlot: string; }`
- `OperationRef#inputDigest` · contract property readonly：`string`
- `OperationRef#operationId` · contract property readonly：`string`
- `OperationRef#operationSlot` · contract property readonly：`string`
- `OperationRef#providerId` · contract property readonly：`string`
- `OperationRef#resourceKey` · contract property readonly：`string`
- `OperationRef#resourceNamespace` · contract property readonly：`string`

### OwnerIncarnation

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：实际 Host 进程的受信 incarnation 身份。
- 类型声明：`interface OwnerIncarnation { readonly id: string; readonly hostId: string; readonly processId: number; readonly incarnationNonce: string; }`
- `OwnerIncarnation#hostId` · contract property readonly：`string`
- `OwnerIncarnation#id` · contract property readonly：`string`
- `OwnerIncarnation#incarnationNonce` · contract property readonly：`string`
- `OwnerIncarnation#processId` · contract property readonly：`number`

### PendingWaitView

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：当前授权下的等待视图；发布状态与期望修订用于精确确认和重入。
- 类型声明：`interface PendingWaitView { readonly runId: string; readonly waitId: string; readonly spec: WaitSpec; readonly expectedRevision: number; readonly publicationRevision: number; readonly expectedControlRevision: number; readonly phase: 'pending' \| 'consumed'; readonly publication: 'pending' \| 'acknowledged'; }`
- `PendingWaitView#expectedControlRevision` · contract property readonly：`number`
- `PendingWaitView#expectedRevision` · contract property readonly：`number`
- `PendingWaitView#phase` · contract property readonly：`"pending" \| "consumed"`
- `PendingWaitView#publication` · contract property readonly：`"pending" \| "acknowledged"`
- `PendingWaitView#publicationRevision` · contract property readonly：`number`
- `PendingWaitView#runId` · contract property readonly：`string`
- `PendingWaitView#spec` · contract property readonly：`WaitSpec`
- `PendingWaitView#waitId` · contract property readonly：`string`

### PreparedMemoryModelRequest

- 分类：`type`；声明：`dist/workflow-memory-context.d.ts`
- 职责：仅组装函数签发的不透明模型请求，不公开原始请求或构造入口。
- 类型声明：`type PreparedMemoryModelRequest = PreparedMemoryModelHandle`

### routeWorkflowOutcome

- 分类：`function`；声明：`dist/native-workflow-composition.d.ts`
- 职责：显式路由六种 Workflow 结果。
- 调用签名：`<T, R>(outcome: Result<T>, exits: Readonly<Record<"COMPLETE" \| "REJECT" \| "ASK" \| "WAIT" \| "UNKNOWN" \| "FAILED", (outcome: Result<T>) => R \| Promise<R>>>): Promise<R>`

### RunPage

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：有界的任务状态页及不透明游标。
- 类型声明：`interface RunPage { readonly records: readonly RunView[]; readonly complete: boolean; readonly nextCursor?: string; }`
- `RunPage#complete` · contract property readonly：`boolean`
- `RunPage#nextCursor` · contract property readonly optional：`string`
- `RunPage#records` · contract property readonly：`readonly RunView[]`

### RunPhase

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：持久逻辑运行的操作阶段，独立于业务 Outcome。
- 类型声明：`type RunPhase = 'CREATED' \| 'RUNNING' \| 'WAITING' \| 'PAUSED' \| 'RECOVERING' \| 'UNKNOWN' \| 'SUCCEEDED' \| 'FAILED' \| 'REJECTED' \| 'CANCELLED' \| 'TIMED_OUT'`

### runRecognitionHandling

- 分类：`function`；声明：`dist/native-workflow-composition.d.ts`
- 职责：两个固定叶子角色的便捷组合：识别 COMPLETE 才进入处理，两个角色共享一根额度。 各角色的输入、输出、领域规则与授权由调用方定义；复杂流程直接组合 Session/Context。 完整成功路径需要 2 次调用、5 个步骤和 1 层深度；不是业务全量预算预检或等待恢复协议。
- 调用签名：`<Intent, Output>(limits: WorkflowLimits, recognize: () => StandardWorkflowOutcome<Intent> \| Promise<StandardWorkflowOutcome<Intent>>, handle: (intent: Intent) => StandardWorkflowOutcome<Output> \| Promise<StandardWorkflowOutcome<Output>>): Promise<StandardWorkflowOutcome<Output>>`

### RunView

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：当前授权下返回的持久运行状态投影。
- 类型声明：`interface RunView { readonly id: string; readonly rootId: string; readonly parentId?: string; readonly pin: DefinitionPin; readonly phase: RunPhase; readonly revision: number; readonly controlRevision: number; readonly epoch: number; readonly delivery: 'pending' \| 'acknowledged' \| 'unavailable'; readonly reason?: string; }`
- `RunView#controlRevision` · contract property readonly：`number`
- `RunView#delivery` · contract property readonly：`"unavailable" \| "pending" \| "acknowledged"`
- `RunView#epoch` · contract property readonly：`number`
- `RunView#id` · contract property readonly：`string`
- `RunView#parentId` · contract property readonly optional：`string`
- `RunView#phase` · contract property readonly：`RunPhase`
- `RunView#pin` · contract property readonly：`DefinitionPin`
- `RunView#reason` · contract property readonly optional：`string`
- `RunView#revision` · contract property readonly：`number`
- `RunView#rootId` · contract property readonly：`string`

### runWorkflowRegion

- 分类：`function`；声明：`dist/workflow-region.d.ts`
- 职责：在已有受控根内执行有界原生区域，复用实际节点、作用域和共享预算。
- 调用签名：`<I, O>(root: NativeWorkflowContext, definition: WorkflowRegionDefinition<I, O>, input: I, initial?: readonly WorkflowNodeProposal[]): Promise<StandardWorkflowOutcome<O>>`

### selectMemoryContext

- 分类：`function`；声明：`dist/workflow-memory-context.d.ts`
- 职责：显式必需引用及候选顺序来自可信域代码，不自动推断义务。
- 调用签名：`<M extends object>(root: NativeWorkflowContext, memory: WorkflowMemoryElement<M>, maxItems: number, maxBytes: number, selection: MemorySelection): DurableReply<ContextProjection>`

### SourceReference

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：受信来源身份、修订及可选有效期。
- 类型声明：`interface SourceReference { readonly sourceId: string; readonly revision: string; readonly scope: MemoryScope; readonly validUntil?: number; }`
- `SourceReference#revision` · contract property readonly：`string`
- `SourceReference#scope` · contract property readonly：`MemoryScope`
- `SourceReference#sourceId` · contract property readonly：`string`
- `SourceReference#validUntil` · contract property readonly optional：`number`

### StandardWorkflowOutcome

- 分类：`type`；声明：`dist/standard-workflow.d.ts`
- 职责：明确区分业务完成与非成功终态，禁止把 stopped/未知误报为成功。
- 类型声明：`type StandardWorkflowOutcome<Output> = { readonly status: 'COMPLETE'; readonly value: Output; } \| { readonly status: 'REJECT' \| 'ASK' \| 'WAIT' \| 'UNKNOWN' \| 'FAILED'; readonly reason: { readonly code: string; readonly message: string; }; }`
- `StandardWorkflowOutcome#status` · contract property readonly：`"COMPLETE" \| "REJECT" \| "ASK" \| "WAIT" \| "UNKNOWN" \| "FAILED"`

### StandardWorkflowSession

- 分类：`execution-support`；声明：`dist/native-workflow-composition.d.ts`
- 职责：每个业务根 Workflow 显式创建独立会话，内部不包含 KDP/Package Loader。
- 获取方式：public constructor / new
- 构造声明：`(limits: WorkflowLimits, control?: WorkflowControlOptions): StandardWorkflowSession`
- `StandardWorkflowSession#dispositions` · instance method：`() => readonly WorkflowObservation[]`；调用：`(): readonly WorkflowObservation[]`
- `StandardWorkflowSession#executionFlow` · instance method：`() => ExecutionFlowSnapshot`；调用：`(): ExecutionFlowSnapshot`
- `StandardWorkflowSession#run` · instance method：`<T>(action: WorkflowHandler<T>, completion?: WorkflowCompletionPolicy<T>) => Promise<Result<T>>`；调用：`<T>(action: WorkflowHandler<T>, completion?: WorkflowCompletionPolicy<T>): Promise<Result<T>>`

### StoreOptions

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：可信 Host 提供的客户端存储启动选项。
- 类型声明：`interface StoreOptions { readonly path: string; readonly namespace: string; readonly storeId: string; readonly policy: TrustedHostPolicy; readonly limits?: Readonly<Partial<DurableStoreLimits>>; readonly declarations: DurableRebindManifest; }`
- `StoreOptions#declarations` · contract property readonly：`DurableRebindManifest`
- `StoreOptions#limits` · contract property readonly optional：`Readonly<Partial<DurableStoreLimits>>`
- `StoreOptions#namespace` · contract property readonly：`string`
- `StoreOptions#path` · contract property readonly：`string`
- `StoreOptions#policy` · contract property readonly：`TrustedHostPolicy`
- `StoreOptions#storeId` · contract property readonly：`string`

### TrustedHostPolicy

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：应用当前授权、时钟、连续性及所有权的可信边界。
- 类型声明：`interface TrustedHostPolicy { readonly currentOwner: () => OwnerIncarnation; readonly confirmContinuity: (identity: KnownStoreIdentity) => DurableReply<void>; readonly trustedNow: () => DurableReply<TrustedTime>; readonly verifyCurrentness: (subject: RestoreSubject) => Promise<DurableReply<CurrentnessEvidence>>; readonly authorize: (request: AccessRequest) => DurableReply<void>; readonly confirmExclusiveMaintenance: (identity: KnownStoreIdentity) => DurableReply<void>; readonly confirmFormerStopped: (previous: OwnerIncarnation) => DurableReply<void>; }`
- `TrustedHostPolicy#authorize` · contract callback readonly：`(request: AccessRequest) => DurableReply<void>`；调用：`(request: AccessRequest): DurableReply<void>`
- `TrustedHostPolicy#confirmContinuity` · contract callback readonly：`(identity: KnownStoreIdentity) => DurableReply<void>`；调用：`(identity: KnownStoreIdentity): DurableReply<void>`
- `TrustedHostPolicy#confirmExclusiveMaintenance` · contract callback readonly：`(identity: KnownStoreIdentity) => DurableReply<void>`；调用：`(identity: KnownStoreIdentity): DurableReply<void>`
- `TrustedHostPolicy#confirmFormerStopped` · contract callback readonly：`(previous: OwnerIncarnation) => DurableReply<void>`；调用：`(previous: OwnerIncarnation): DurableReply<void>`
- `TrustedHostPolicy#currentOwner` · contract callback readonly：`() => OwnerIncarnation`；调用：`(): OwnerIncarnation`
- `TrustedHostPolicy#trustedNow` · contract callback readonly：`() => DurableReply<TrustedTime>`；调用：`(): DurableReply<TrustedTime>`
- `TrustedHostPolicy#verifyCurrentness` · contract callback readonly：`(subject: RestoreSubject) => Promise<DurableReply<CurrentnessEvidence>>`；调用：`(subject: RestoreSubject): Promise<DurableReply<CurrentnessEvidence>>`

### TrustedTime

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：受信时钟读数及其来源。
- 类型声明：`interface TrustedTime { readonly wallMs: number; readonly sourceId: string; }`
- `TrustedTime#sourceId` · contract property readonly：`string`
- `TrustedTime#wallMs` · contract property readonly：`number`

### TypedDecisionAdapter

- 分类：`type`；声明：`dist/standard-typed-decision.d.ts`
- 职责：可信宿主提供的真实推理适配器，必须在取消后有界结算自身操作。
- 类型声明：`interface TypedDecisionAdapter { readonly id: string; readonly revision: string; readonly limits: Readonly<{ requestBytes: number; responseBytes: number; timeoutMs: number; }>; readonly scoreSemantics?: string; infer(projection: TypedDecisionProjection, signal: AbortSignal): Promise<TypedDecisionResult>; }`
- `TypedDecisionAdapter#id` · contract property readonly：`string`
- `TypedDecisionAdapter#infer` · contract method：`(projection: TypedDecisionProjection, signal: AbortSignal) => Promise<TypedDecisionResult>`；调用：`(projection: TypedDecisionProjection, signal: AbortSignal): Promise<TypedDecisionResult>`
- `TypedDecisionAdapter#limits` · contract property readonly：`Readonly<{ requestBytes: number; responseBytes: number; timeoutMs: number; }>`
- `TypedDecisionAdapter#revision` · contract property readonly：`string`
- `TypedDecisionAdapter#scoreSemantics` · contract property readonly optional：`string`

### TypedDecisionElement

- 分类：`standard-element`；声明：`dist/standard-typed-decision.d.ts`
- 职责：单次有界非对话推理；使用原根 Workflow 预算与记录，不增加模型 token 账本。
- 获取方式：public constructor / new
- 构造声明：`(adapter: TypedDecisionAdapter): TypedDecisionElement`
- `TypedDecisionElement#decide` · instance method：`(root: NativeWorkflowContext, request: TypedDecisionRequest, current: () => boolean) => Promise<StandardWorkflowOutcome<TypedDecisionResult>>`；调用：`(root: NativeWorkflowContext, request: TypedDecisionRequest, current: () => boolean): Promise<StandardWorkflowOutcome<TypedDecisionResult>>`

### TypedDecisionProjection

- 分类：`type`；声明：`dist/standard-typed-decision.d.ts`
- 职责：非对话决策适配器收到的语义投影，不包含运行或资产引用。
- 类型声明：`interface TypedDecisionProjection { readonly decisionId: string; readonly goal: string; readonly context: StandardJsonValue; readonly candidates: readonly Readonly<{ id: string; definition: string; }>[]; }`
- `TypedDecisionProjection#candidates` · contract property readonly：`readonly Readonly<{ id: string; definition: string; }>[]`
- `TypedDecisionProjection#context` · contract property readonly：`StandardJsonValue`
- `TypedDecisionProjection#decisionId` · contract property readonly：`string`
- `TypedDecisionProjection#goal` · contract property readonly：`string`

### TypedDecisionRequest

- 分类：`type`；声明：`dist/standard-typed-decision.d.ts`
- 职责：当前决策及业务提供的事实、计划、资产版本引用。
- 类型声明：`interface TypedDecisionRequest extends TypedDecisionProjection { readonly revision: string; readonly factsRef: string; readonly planRef: string; readonly assetRefs: readonly string[]; }`
- `TypedDecisionRequest#assetRefs` · contract property readonly：`readonly string[]`
- `TypedDecisionRequest#candidates` · contract property readonly：`readonly Readonly<{ id: string; definition: string; }>[]`
- `TypedDecisionRequest#context` · contract property readonly：`StandardJsonValue`
- `TypedDecisionRequest#decisionId` · contract property readonly：`string`
- `TypedDecisionRequest#factsRef` · contract property readonly：`string`
- `TypedDecisionRequest#goal` · contract property readonly：`string`
- `TypedDecisionRequest#planRef` · contract property readonly：`string`
- `TypedDecisionRequest#revision` · contract property readonly：`string`

### TypedDecisionResult

- 分类：`type`；声明：`dist/standard-typed-decision.d.ts`
- 职责：类型化结果只提出候选，不授权执行业务效果。
- 类型声明：`type TypedDecisionResult = Readonly<{ kind: 'choice'; candidateId: string; score?: number; }> \| Readonly<{ kind: 'abstain'; }>`
- `TypedDecisionResult#kind` · contract property：`"choice" \| "abstain"`

### validateArtifactReference

- 分类：`function`；声明：`dist/durable-artifact.d.ts`
- 职责：已接纳持久根中的类型化引用核验，每次使用必须通过真实外部当前性验证。
- 调用签名：`<T>(root: NativeWorkflowContext, ref: ArtifactReference, verify: (ref: ArtifactReference) => Promise<DurableReply<T>>): Promise<DurableReply<T>>`

### validateMemoryArtifact

- 分类：`function`；声明：`dist/workflow-memory-context.d.ts`
- 职责：记忆相关 Artifact 使用现有真实外部核验，跨越 await 后不交付过期事实。
- 调用签名：`<T>(root: NativeWorkflowContext, projection: ContextProjection, ref: ArtifactReference, verify: (ref: ArtifactReference) => Promise<DurableReply<T>>): Promise<DurableReply<T>>`

### WaitEvent

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：等待事件：Host 提交的输入投影；只有经登记来源验证后才成为已接受输入。
- 类型声明：`interface WaitEvent { readonly waitId: string; readonly eventId: string; readonly expectedRevision: number; readonly correlation: string; readonly sourceId: string; readonly decisionKey: string; readonly expectedControlRevision: number; readonly payload: StandardJsonValue; }`
- `WaitEvent#correlation` · contract property readonly：`string`
- `WaitEvent#decisionKey` · contract property readonly：`string`
- `WaitEvent#eventId` · contract property readonly：`string`
- `WaitEvent#expectedControlRevision` · contract property readonly：`number`
- `WaitEvent#expectedRevision` · contract property readonly：`number`
- `WaitEvent#payload` · contract property readonly：`StandardJsonValue`
- `WaitEvent#sourceId` · contract property readonly：`string`
- `WaitEvent#waitId` · contract property readonly：`string`

### WaitKind

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：等待的业务种类。
- 类型声明：`type WaitKind = 'user' \| 'approval' \| 'child' \| 'external-job' \| 'time' \| 'dependency' \| 'readback'`

### WaitSource

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：登记的等待来源：原生身份、pin、类型化 codec 与事务外的真实验证；不是字符串授权。
- 类型声明：`interface WaitSource<P> { readonly id: string; readonly pin: string; readonly codec: DurableValueCodec<P>; readonly verify: (event: WaitEvent) => Promise<DurableReply<WaitVerification<P>>>; }`
- `WaitSource#codec` · contract property readonly：`DurableValueCodec<P>`
- `WaitSource#id` · contract property readonly：`string`
- `WaitSource#pin` · contract property readonly：`string`
- `WaitSource#verify` · contract callback readonly：`(event: WaitEvent) => Promise<DurableReply<WaitVerification<P>>>`；调用：`(event: WaitEvent): Promise<DurableReply<WaitVerification<P>>>`

### WaitSpec

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：等待规格：来源、关联、决策键、可选时效与无秘密的 Host 提示投影。
- 类型声明：`interface WaitSpec { readonly kind: WaitKind; readonly sourceId: string; readonly correlation: string; readonly decisionKey: string; readonly expiresAt?: number; readonly dueAt?: number; readonly inputCodecId: string; readonly prompt: StandardJsonValue; }`
- `WaitSpec#correlation` · contract property readonly：`string`
- `WaitSpec#decisionKey` · contract property readonly：`string`
- `WaitSpec#dueAt` · contract property readonly optional：`number`
- `WaitSpec#expiresAt` · contract property readonly optional：`number`
- `WaitSpec#inputCodecId` · contract property readonly：`string`
- `WaitSpec#kind` · contract property readonly：`WaitKind`
- `WaitSpec#prompt` · contract property readonly：`StandardJsonValue`
- `WaitSpec#sourceId` · contract property readonly：`string`

### WaitVerification

- 分类：`type`；声明：`dist/durable-contract.d.ts`
- 职责：来源验证结果：类型化投影、来源修订与非授权的证据引用；不含可重用的审批令牌或凭据。
- 类型声明：`interface WaitVerification<P> { readonly value: P; readonly sourceRevision: string; readonly evidenceRef: string; }`
- `WaitVerification#evidenceRef` · contract property readonly：`string`
- `WaitVerification#sourceRevision` · contract property readonly：`string`
- `WaitVerification#value` · contract property readonly：`P`

### WorkflowActorOptions

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：XState 实际快照的同步有限语义投影，不序列化 actor 内部状态。
- 类型声明：`interface WorkflowActorOptions<Snapshot> { readonly project: (snapshot: Snapshot) => StandardJsonValue; readonly maxProjections: number; }`
- `WorkflowActorOptions#maxProjections` · contract property readonly：`number`
- `WorkflowActorOptions#project` · contract callback readonly：`(snapshot: Snapshot) => StandardJsonValue`；调用：`(snapshot: Snapshot): StandardJsonValue`

### WorkflowAttempt

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：实际调用结算事实与候选业务结果分离。
- 类型声明：`type WorkflowAttempt<O> = Readonly<{ kind: 'returned'; outcome: Outcome<O>; }> \| Readonly<{ kind: 'exception' \| 'cancelled' \| 'timeout' \| 'unsettled'; code: string; }>`
- `WorkflowAttempt#kind` · contract property：`"returned" \| "exception" \| "cancelled" \| "timeout" \| "unsettled"`

### WorkflowCall

- 分类：`type`；声明：`dist/standard-external-workflow.d.ts`
- 职责：外部调用与父运行、作用域关联。
- 类型声明：`interface WorkflowCall extends WorkflowIdentity { readonly correlation: string; readonly parentRun: string; readonly parentScope: string; readonly input: StandardJsonValue; }`
- `WorkflowCall#contract` · contract property readonly：`string`
- `WorkflowCall#correlation` · contract property readonly：`string`
- `WorkflowCall#input` · contract property readonly：`StandardJsonValue`
- `WorkflowCall#packagePin` · contract property readonly：`string`
- `WorkflowCall#parentRun` · contract property readonly：`string`
- `WorkflowCall#parentScope` · contract property readonly：`string`
- `WorkflowCall#revision` · contract property readonly：`string`

### WorkflowCapability

- 分类：`type`；声明：`dist/workflow-region-contract.d.ts`
- 职责：工厂分配的能力身份；仅声明名称与种类，不暴露可执行回调。
- 类型声明：`interface WorkflowCapability { readonly id: string; readonly kind: 'function' \| 'region'; }`
- `WorkflowCapability#id` · contract property readonly：`string`
- `WorkflowCapability#kind` · contract property readonly：`"function" \| "region"`

### WorkflowCompletionPolicy

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：受控根任务在真实本地操作结算后验证当前业务目标。
- 类型声明：`interface WorkflowCompletionPolicy<T> { readonly goal: string; readonly requiredKnowledge: readonly EvidenceRequirement<string>[]; readonly terminalReads: number; readonly observe?: (value: T, scope: WorkflowTerminalContext) => Maybe<Outcome<readonly EvidenceObservation<string, unknown>[]>>; readonly validate: (value: T, context: WorkflowContextView) => Outcome<void>; }`
- `WorkflowCompletionPolicy#goal` · contract property readonly：`string`
- `WorkflowCompletionPolicy#observe` · contract callback readonly optional：`(value: T, scope: WorkflowTerminalContext) => Maybe<Outcome<readonly EvidenceObservation<string, unknown>[]>>`；调用：`(value: T, scope: WorkflowTerminalContext): Maybe<Outcome<readonly EvidenceObservation<string, unknown>[]>>`
- `WorkflowCompletionPolicy#requiredKnowledge` · contract property readonly：`readonly EvidenceRequirement<string>[]`
- `WorkflowCompletionPolicy#terminalReads` · contract property readonly：`number`
- `WorkflowCompletionPolicy#validate` · contract callback readonly：`(value: T, context: WorkflowContextView) => Outcome<void>`；调用：`(value: T, context: WorkflowContextView): Outcome<void>`

### WorkflowContextView

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：当前作用域的有限语义投影；原生业务值不自动序列化。
- 类型声明：`interface WorkflowContextView { readonly runId: string; readonly scopeId: string; readonly goal: string; readonly stage: string; readonly factRevision: number; readonly planRevision?: number; readonly knowledge: EvidenceResolution<string, unknown> \| undefined; readonly capabilities: readonly string[]; readonly constraints: readonly string[]; readonly progress: readonly Readonly<{ instanceId: string; definitionId: string; state: 'pending' \| 'running' \| 'accepted' \| 'rejected' \| 'skipped' \| 'stale' \| 'unknown' \| 'removed'; }>[]; readonly feedbackRevision: number; readonly remaining: Readonly<{ calls: number; steps: number; maxDescendantDepth: number; work: number; events: number; activeMs: number; wallMs?: number; localWork: number; }>; }`
- `WorkflowContextView#capabilities` · contract property readonly：`readonly string[]`
- `WorkflowContextView#constraints` · contract property readonly：`readonly string[]`
- `WorkflowContextView#factRevision` · contract property readonly：`number`
- `WorkflowContextView#feedbackRevision` · contract property readonly：`number`
- `WorkflowContextView#goal` · contract property readonly：`string`
- `WorkflowContextView#knowledge` · contract property readonly：`EvidenceResolution<string, unknown> \| undefined`
- `WorkflowContextView#planRevision` · contract property readonly optional：`number`
- `WorkflowContextView#progress` · contract property readonly：`readonly Readonly<{ instanceId: string; definitionId: string; state: "pending" \| "running" \| "accepted" \| "rejected" \| "skipped" \| "stale" \| "unknown" \| "removed"; }>[]`
- `WorkflowContextView#remaining` · contract property readonly：`Readonly<{ calls: number; steps: number; maxDescendantDepth: number; work: number; events: number; activeMs: number; wallMs?: number; localWork: number; }>`
- `WorkflowContextView#runId` · contract property readonly：`string`
- `WorkflowContextView#scopeId` · contract property readonly：`string`
- `WorkflowContextView#stage` · contract property readonly：`string`

### WorkflowControlLimits

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：统一根任务的有限资源合同。
- 类型声明：`interface WorkflowControlLimits { readonly maxWork: number; readonly maxActiveMs: number; readonly maxWallMs?: number; readonly maxSettlementMs: number; readonly maxNoProgress: number; readonly maxEvents: number; readonly maxActiveScopes: number; readonly model?: Readonly<{ maxCalls: number; maxRetries: number; maxOutputTokens: number; }>; }`
- `WorkflowControlLimits#maxActiveMs` · contract property readonly：`number`
- `WorkflowControlLimits#maxActiveScopes` · contract property readonly：`number`
- `WorkflowControlLimits#maxEvents` · contract property readonly：`number`
- `WorkflowControlLimits#maxNoProgress` · contract property readonly：`number`
- `WorkflowControlLimits#maxSettlementMs` · contract property readonly：`number`
- `WorkflowControlLimits#maxWallMs` · contract property readonly optional：`number`
- `WorkflowControlLimits#maxWork` · contract property readonly：`number`
- `WorkflowControlLimits#model` · contract property readonly optional：`Readonly<{ maxCalls: number; maxRetries: number; maxOutputTokens: number; }>`

### WorkflowControlOptions

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：根任务的可信事实策略、取消与同步观察。
- 类型声明：`interface WorkflowControlOptions { readonly limits: WorkflowControlLimits; readonly signal?: AbortSignal; readonly knowledge: WorkflowKnowledgePolicy; readonly current: () => boolean; readonly executionFlow?: Readonly<{ maxRecords: number; }>; readonly observe?: (record: WorkflowObservation) => void; readonly evidence?: Readonly<{ required: boolean; emit: (record: WorkflowObservation) => Outcome<void>; }>; }`
- `WorkflowControlOptions#current` · contract callback readonly：`() => boolean`；调用：`(): boolean`
- `WorkflowControlOptions#evidence` · contract property readonly optional：`Readonly<{ required: boolean; emit: (record: WorkflowObservation) => Outcome<void>; }>`
- `WorkflowControlOptions#executionFlow` · contract property readonly optional：`Readonly<{ maxRecords: number; }>`
- `WorkflowControlOptions#knowledge` · contract property readonly：`WorkflowKnowledgePolicy`
- `WorkflowControlOptions#limits` · contract property readonly：`WorkflowControlLimits`
- `WorkflowControlOptions#observe` · contract callback readonly optional：`(record: WorkflowObservation) => void`；调用：`(record: WorkflowObservation): void`
- `WorkflowControlOptions#signal` · contract property readonly optional：`AbortSignal`

### WorkflowEdit

- 分类：`type`；声明：`dist/workflow-region-contract.d.ts`
- 职责：有限区域编辑候选，不直接改写实际流程。
- 类型声明：`type WorkflowEdit = Readonly<{ kind: 'insert'; gap: string; before?: string; node: WorkflowNodeProposal; }> \| Readonly<{ kind: 'reuse'; gap: string; before?: string; template: string; alias: string; }> \| Readonly<{ kind: 'skip' \| 'remove'; node: string; }> \| Readonly<{ kind: 'move'; node: string; before?: string; }> \| Readonly<{ kind: 'rebind'; node: string; input: string; to: WorkflowSlotBinding; }>`
- `WorkflowEdit#kind` · contract property：`"skip" \| "insert" \| "reuse" \| "remove" \| "move" \| "rebind"`

### WorkflowElement

- 分类：`abstract-contract`；声明：`dist/standard-workflow.d.ts`
- 职责：应用级可复用 Workflow Element，不要求 KDP 充当工作流执行中心。
- 获取方式：abstract contract / 不可直接 new
- 构造声明：`<Input, Output>(): WorkflowElement<Input, Output>`
- `WorkflowElement#run` · instance method：`(input: Input) => Promise<StandardWorkflowOutcome<Output>>`；调用：`(input: Input): Promise<StandardWorkflowOutcome<Output>>`

### WorkflowEndpointElement

- 分类：`standard-element`；声明：`dist/standard-external-workflow.d.ts`
- 职责：可信宿主入口：独立子任务会话、有界 JSON、显式授权。 端点归属、认证及持久效果由宿主或业务负责。
- 获取方式：public constructor / new
- 构造声明：`(options: WorkflowEndpointOptions): WorkflowEndpointElement`
- `WorkflowEndpointElement#handle` · instance method：`(raw: unknown) => Promise<WorkflowReply>`；调用：`(raw: unknown): Promise<WorkflowReply>`

### WorkflowEndpointOptions

- 分类：`type`；声明：`dist/standard-external-workflow.d.ts`
- 职责：独立子任务预算及宿主授权、领域执行回调。
- 类型声明：`interface WorkflowEndpointOptions { readonly identity: WorkflowIdentity; readonly limits: WorkflowLimits; readonly authorize: (request: WorkflowCall) => boolean; readonly handle: (input: StandardJsonValue, root: NativeWorkflowContext) => Promise<StandardWorkflowOutcome<StandardJsonValue>>; }`
- `WorkflowEndpointOptions#authorize` · contract callback readonly：`(request: WorkflowCall) => boolean`；调用：`(request: WorkflowCall): boolean`
- `WorkflowEndpointOptions#handle` · contract callback readonly：`(input: StandardJsonValue, root: NativeWorkflowContext) => Promise<StandardWorkflowOutcome<StandardJsonValue>>`；调用：`(input: StandardJsonValue, root: NativeWorkflowContext): Promise<StandardWorkflowOutcome<StandardJsonValue>>`
- `WorkflowEndpointOptions#identity` · contract property readonly：`WorkflowIdentity`
- `WorkflowEndpointOptions#limits` · contract property readonly：`WorkflowLimits`

### WorkflowFunctionBinding

- 分类：`type`；声明：`dist/workflow-region-contract.d.ts`
- 职责：原生领域 Function 的输入装配、受控节点及输出编码。
- 类型声明：`interface WorkflowFunctionBinding<I, O> { readonly id: string; readonly description: string; readonly inputs: Readonly<Record<string, WorkflowSlot<unknown>>>; readonly outputs: Readonly<Record<string, WorkflowSlot<unknown>>>; readonly input: (reader: WorkflowSlotReader) => Outcome<I>; readonly node: WorkflowNode<I, O>; readonly output: (value: O, writer: WorkflowSlotWriter) => Outcome<void>; readonly model?: Readonly<{ schema: J; describe: string; }>; }`
- `WorkflowFunctionBinding#description` · contract property readonly：`string`
- `WorkflowFunctionBinding#id` · contract property readonly：`string`
- `WorkflowFunctionBinding#input` · contract callback readonly：`(reader: WorkflowSlotReader) => Outcome<I>`；调用：`(reader: WorkflowSlotReader): StandardWorkflowOutcome<I>`
- `WorkflowFunctionBinding#inputs` · contract property readonly：`Readonly<Record<string, WorkflowSlot<unknown>>>`
- `WorkflowFunctionBinding#model` · contract property readonly optional：`Readonly<{ schema: J; describe: string; }>`
- `WorkflowFunctionBinding#node` · contract property readonly：`WorkflowNode<I, O>`
- `WorkflowFunctionBinding#output` · contract callback readonly：`(value: O, writer: WorkflowSlotWriter) => Outcome<void>`；调用：`(value: O, writer: WorkflowSlotWriter): StandardWorkflowOutcome<void>`
- `WorkflowFunctionBinding#outputs` · contract property readonly：`Readonly<Record<string, WorkflowSlot<unknown>>>`

### WorkflowIdentity

- 分类：`type`；声明：`dist/standard-external-workflow.d.ts`
- 职责：业务声明的外部 Workflow 合同、修订及包指纹。
- 类型声明：`interface WorkflowIdentity { readonly contract: string; readonly revision: string; readonly packagePin: string; }`
- `WorkflowIdentity#contract` · contract property readonly：`string`
- `WorkflowIdentity#packagePin` · contract property readonly：`string`
- `WorkflowIdentity#revision` · contract property readonly：`string`

### WorkflowKnowledgeFrame

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：当前可信证据范围与单调事实版本。
- 类型声明：`interface WorkflowKnowledgeFrame { readonly epoch: number; readonly context: EvidenceContext; }`
- `WorkflowKnowledgeFrame#context` · contract property readonly：`EvidenceContext`
- `WorkflowKnowledgeFrame#epoch` · contract property readonly：`number`

### WorkflowKnowledgePolicy

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：域提供事实读取与比较策略，SDK 只执行有限验证。
- 类型声明：`interface WorkflowKnowledgePolicy { readonly current: () => WorkflowKnowledgeFrame; readonly equal: (key: string, left: unknown, right: unknown) => boolean; readonly rank?: (observation: EvidenceObservation<string, unknown>) => number; readonly maxItems: number; }`
- `WorkflowKnowledgePolicy#current` · contract callback readonly：`() => WorkflowKnowledgeFrame`；调用：`(): WorkflowKnowledgeFrame`
- `WorkflowKnowledgePolicy#equal` · contract callback readonly：`(key: string, left: unknown, right: unknown) => boolean`；调用：`(key: string, left: unknown, right: unknown): boolean`
- `WorkflowKnowledgePolicy#maxItems` · contract property readonly：`number`
- `WorkflowKnowledgePolicy#rank` · contract callback readonly optional：`(observation: EvidenceObservation<string, unknown>) => number`；调用：`(observation: EvidenceObservation<string, unknown>): number`

### WorkflowLimits

- 分类：`type`；声明：`dist/native-workflow-composition.d.ts`
- 职责：同一根 Workflow 的共享调用和步骤额度；不是 Package 的运行时安全验证。
- 类型声明：`interface WorkflowLimits { readonly maxCalls: number; readonly maxSteps: number; readonly maxDepth: number; }`
- `WorkflowLimits#maxCalls` · contract property readonly：`number`
- `WorkflowLimits#maxDepth` · contract property readonly：`number`
- `WorkflowLimits#maxSteps` · contract property readonly：`number`

### WorkflowMemoryElement

- 分类：`standard-element`；声明：`dist/durable-workflow.d.ts`
- 职责：受信领域的类型化记忆管理入口；句柄不授予额外作用域权限。
- 获取方式：仅 factory / 不可直接 new
- `WorkflowMemoryElement#capture` · instance method：`<K extends keyof M & string>(key: K, scope: MemoryScope, candidate: MemoryCandidate<M[K]>) => DurableReply<MemoryRef>`；调用：`<K extends keyof M & string>(key: K, scope: MemoryScope, candidate: MemoryCandidate<M[K]>): DurableReply<MemoryRef>`
- `WorkflowMemoryElement#correct` · instance method：`<K extends keyof M & string>(key: K, ref: MemoryRef, candidate: MemoryCandidate<M[K]>) => DurableReply<MemoryRef>`；调用：`<K extends keyof M & string>(key: K, ref: MemoryRef, candidate: MemoryCandidate<M[K]>): DurableReply<MemoryRef>`
- `WorkflowMemoryElement#handoff` · instance method：`(ref: MemoryRef, target: MemoryScope) => DurableReply<MemoryRef>`；调用：`(ref: MemoryRef, target: MemoryScope): DurableReply<MemoryRef>`
- `WorkflowMemoryElement#metadata` · instance method：`(ref: MemoryRef) => DurableReply<MemoryMetadata>`；调用：`(ref: MemoryRef): DurableReply<MemoryMetadata>`
- `WorkflowMemoryElement#query` · instance method：`<K extends keyof M & string>(key: K, request: MemoryQuery) => DurableReply<MemoryPage<M[K]>>`；调用：`<K extends keyof M & string>(key: K, request: MemoryQuery): DurableReply<MemoryPage<M[K]>>`
- `WorkflowMemoryElement#queryMetadata` · instance method：`(key: keyof M & string, request: MemoryQuery) => DurableReply<Readonly<{ records: readonly MemoryMetadata[]; examined: number; complete: boolean; nextCursor?: string; }>>`；调用：`(key: keyof M & string, request: MemoryQuery): DurableReply<Readonly<{ records: readonly MemoryMetadata[]; examined: number; complete: boolean; nextCursor?: string; }>>`
- `WorkflowMemoryElement#read` · instance method：`<K extends keyof M & string>(key: K, ref: MemoryRef) => DurableReply<MemoryRecord<M[K]>>`；调用：`<K extends keyof M & string>(key: K, ref: MemoryRef): DurableReply<MemoryRecord<M[K]>>`
- `WorkflowMemoryElement#remove` · instance method：`(ref: MemoryRef) => DurableReply<void>`；调用：`(ref: MemoryRef): DurableReply<void>`
- `WorkflowMemoryElement#revoke` · instance method：`(ref: MemoryRef) => DurableReply<void>`；调用：`(ref: MemoryRef): DurableReply<void>`

### WorkflowNode

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：固定、动态及复合 Workflow 共用的原生类型化节点合同。
- 类型声明：`interface WorkflowNode<I, O> { readonly id: string; readonly goal: string; readonly requiredKnowledge: readonly EvidenceRequirement<string>[]; readonly knowledge?: (input: I, scope: NativeWorkflowContext) => Maybe<Outcome<readonly EvidenceObservation<string, unknown>[]>>; readonly before: (input: I, scope: NativeWorkflowContext, context: WorkflowContextView) => Maybe<Outcome<void>>; readonly run: (input: I, scope: NativeWorkflowContext, context: WorkflowContextView) => Maybe<Outcome<O>>; readonly terminalReads?: number; readonly after: (input: I, actual: WorkflowAttempt<O>, scope: WorkflowTerminalContext) => Maybe<Outcome<void>>; readonly cleanup?: (input: I, actual: WorkflowAttempt<O>) => Maybe<void>; readonly project: (actual: WorkflowAttempt<O>) => Readonly<{ effect: 'none' \| 'committed' \| 'unknown' \| 'not-applicable'; receiptId?: string; detail: StandardJsonValue; }>; readonly replay?: 'pure-read-only' \| 'never'; readonly context?: (input: I) => Readonly<{ constraints: readonly string[]; capabilities: readonly string[]; feedbackRevision: number; }>; }`
- `WorkflowNode#after` · contract callback readonly：`(input: I, actual: WorkflowAttempt<O>, scope: WorkflowTerminalContext) => Maybe<Outcome<void>>`；调用：`(input: I, actual: WorkflowAttempt<O>, scope: WorkflowTerminalContext): Maybe<Outcome<void>>`
- `WorkflowNode#before` · contract callback readonly：`(input: I, scope: NativeWorkflowContext, context: WorkflowContextView) => Maybe<Outcome<void>>`；调用：`(input: I, scope: NativeWorkflowContext, context: WorkflowContextView): Maybe<Outcome<void>>`
- `WorkflowNode#cleanup` · contract callback readonly optional：`(input: I, actual: WorkflowAttempt<O>) => Maybe<void>`；调用：`(input: I, actual: WorkflowAttempt<O>): Maybe<void>`
- `WorkflowNode#context` · contract callback readonly optional：`(input: I) => Readonly<{ constraints: readonly string[]; capabilities: readonly string[]; feedbackRevision: number; }>`；调用：`(input: I): Readonly<{ constraints: readonly string[]; capabilities: readonly string[]; feedbackRevision: number; }>`
- `WorkflowNode#goal` · contract property readonly：`string`
- `WorkflowNode#id` · contract property readonly：`string`
- `WorkflowNode#knowledge` · contract callback readonly optional：`(input: I, scope: NativeWorkflowContext) => Maybe<Outcome<readonly EvidenceObservation<string, unknown>[]>>`；调用：`(input: I, scope: NativeWorkflowContext): Maybe<Outcome<readonly EvidenceObservation<string, unknown>[]>>`
- `WorkflowNode#project` · contract callback readonly：`(actual: WorkflowAttempt<O>) => Readonly<{ effect: "none" \| "committed" \| "unknown" \| "not-applicable"; receiptId?: string; detail: StandardJsonValue; }>`；调用：`(actual: WorkflowAttempt<O>): Readonly<{ effect: "unknown" \| "not-applicable" \| "committed" \| "none"; receiptId?: string; detail: StandardJsonValue; }>`
- `WorkflowNode#replay` · contract property readonly optional：`"pure-read-only" \| "never"`
- `WorkflowNode#requiredKnowledge` · contract property readonly：`readonly EvidenceRequirement<string>[]`
- `WorkflowNode#run` · contract callback readonly：`(input: I, scope: NativeWorkflowContext, context: WorkflowContextView) => Maybe<Outcome<O>>`；调用：`(input: I, scope: NativeWorkflowContext, context: WorkflowContextView): Maybe<Outcome<O>>`
- `WorkflowNode#terminalReads` · contract property readonly optional：`number`

### WorkflowNodeOptions

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：受控节点绑定的局部知识和当前性策略。
- 类型声明：`interface WorkflowNodeOptions { readonly knowledge: WorkflowKnowledgePolicy; readonly planRevision?: number; readonly current: () => boolean; }`
- `WorkflowNodeOptions#current` · contract callback readonly：`() => boolean`；调用：`(): boolean`
- `WorkflowNodeOptions#knowledge` · contract property readonly：`WorkflowKnowledgePolicy`
- `WorkflowNodeOptions#planRevision` · contract property readonly optional：`number`

### WorkflowNodeProposal

- 分类：`type`；声明：`dist/workflow-region-contract.d.ts`
- 职责：运行期节点提案；接纳之前没有执行权限。
- 类型声明：`interface WorkflowNodeProposal { readonly alias: string; readonly capability: string; readonly input: Readonly<Record<string, WorkflowSlotBinding>>; readonly initial?: readonly WorkflowNodeProposal[]; }`
- `WorkflowNodeProposal#alias` · contract property readonly：`string`
- `WorkflowNodeProposal#capability` · contract property readonly：`string`
- `WorkflowNodeProposal#initial` · contract property readonly optional：`readonly WorkflowNodeProposal[]`
- `WorkflowNodeProposal#input` · contract property readonly：`Readonly<Record<string, WorkflowSlotBinding>>`

### WorkflowObservation

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：运行时最小观察合同；候选结果不是最终裁定。
- 类型声明：`type WorkflowObservation = Readonly<{ runId: string; scopeId: string; parentScopeId?: string; seq: number; factRevision: number; planRevision?: number; stage: string; }> & (Readonly<{ kind: 'scope'; phase: 'open' \| 'stopping' \| 'candidate' \| 'closed'; reason: string; localQuiescent: boolean; outcome?: Outcome<void>; candidateSeq?: number; delivery: 'pending' \| 'satisfied' \| 'failed' \| 'not-required'; }> \| Readonly<{ kind: 'node'; occurrence: WorkflowOccurrence; phase: 'pre-reject' \| 'enter' \| 'skip' \| 'actual' \| 'candidate' \| 'disposition' \| 'invalidate'; entered: boolean; acceptance: 'pending' \| 'accepted' \| 'rejected' \| 'not-applicable' \| 'stale'; candidateSeq?: number; delivery: 'pending' \| 'satisfied' \| 'failed' \| 'not-required'; outcome?: Outcome<void>; post: 'pending' \| 'passed' \| 'failed' \| 'unknown' \| 'not-applicable'; effect: 'none' \| 'committed' \| 'unknown' \| 'not-applicable'; receiptId?: string; reason: string; sources: readonly Readonly<{ key: string; id: string; scope: string; revision: string; status: string; }>[]; detail: StandardJsonValue; }> \| Readonly<{ kind: 'region'; regionId: string; action: 'proposal-rejected' \| 'edit' \| 'feedback' \| 'revalidate' \| 'complete'; beforeRevision: number; afterRevision: number; reason: string; detail: StandardJsonValue; }> \| Readonly<{ kind: 'actor'; definitionId: string; detail: StandardJsonValue; }> \| Readonly<{ kind: 'model'; decisionId: string; action: 'not-needed' \| 'unavailable'; reason: string; usage: ModelUsage; detail: StandardJsonValue; }> \| Readonly<{ kind: 'model'; requestId: string; attempt: number; action: 'selected' \| 'retry' \| 'fallback' \| 'result'; profileId: string; model: string; protocol: 'openai-chat' \| 'anthropic-messages'; reason: string; usage: ModelUsage; detail: StandardJsonValue; }> \| Readonly<{ kind: 'evidence'; delivery: 'failed'; required: boolean; reason: string; }>)`
- `WorkflowObservation#factRevision` · contract property：`number`
- `WorkflowObservation#kind` · contract property：`"model" \| "scope" \| "node" \| "region" \| "actor" \| "evidence"`
- `WorkflowObservation#parentScopeId` · contract property optional：`string`
- `WorkflowObservation#planRevision` · contract property optional：`number`
- `WorkflowObservation#runId` · contract property：`string`
- `WorkflowObservation#scopeId` · contract property：`string`
- `WorkflowObservation#seq` · contract property：`number`
- `WorkflowObservation#stage` · contract property：`string`

### WorkflowOccurrence

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：SDK 分配的作用域、定义、实例和执行尝试标识。
- 类型声明：`interface WorkflowOccurrence { readonly runId: string; readonly scopeId: string; readonly parentScopeId?: string; readonly definitionId: string; readonly instanceId: string; readonly attempt?: number; }`
- `WorkflowOccurrence#attempt` · contract property readonly optional：`number`
- `WorkflowOccurrence#definitionId` · contract property readonly：`string`
- `WorkflowOccurrence#instanceId` · contract property readonly：`string`
- `WorkflowOccurrence#parentScopeId` · contract property readonly optional：`string`
- `WorkflowOccurrence#runId` · contract property readonly：`string`
- `WorkflowOccurrence#scopeId` · contract property readonly：`string`

### WorkflowRegionDefinition

- 分类：`type`；声明：`dist/workflow-region-contract.d.ts`
- 职责：区域声明合同；接纳、递归执行和事实失效由受控 Workflow 实施。
- 类型声明：`interface WorkflowRegionDefinition<I, O> { readonly id: string; readonly goal: string; readonly constraints: readonly string[]; readonly limits: WorkflowRegionLimits; readonly capabilities: readonly WorkflowCapability[]; readonly knowledge: WorkflowKnowledgePolicy; readonly current: () => boolean; readonly requiredKnowledge: readonly EvidenceRequirement<string>[]; readonly optionalKnowledge: readonly EvidenceRequirement<string>[]; readonly contextSlots: Readonly<Record<string, WorkflowSlot<unknown>>>; readonly layout: readonly (Readonly<{ kind: 'anchor'; id: string; node: WorkflowNodeProposal; }> \| Readonly<{ kind: 'gap'; id: string; templates: readonly WorkflowNodeProposal[]; seed: readonly string[]; }>)[]; readonly refresh: (input: I, root: NativeWorkflowContext, previous: WorkflowRegionView \| undefined, writer: WorkflowSlotWriter) => Maybe<Outcome<Readonly<{ changed: readonly string[]; dependencies: readonly EvidenceDependency<string>[]; observations: readonly EvidenceObservation<string, unknown>[]; slotEvidence: Readonly<Record<string, readonly string[]>>; }>>>; readonly plan: (view: WorkflowRegionView, root: NativeWorkflowContext) => Maybe<Outcome<Readonly<{ source: 'native'; decisionSeq?: number; proposal: WorkflowRegionProposal; }> \| Readonly<{ source: 'model'; decisionSeq?: number; proposal: WorkflowRegionProposal; access: Readonly<{ capabilities: readonly string[]; contextSlots: readonly string[]; resultSlots: readonly Readonly<{ node: string; slot: string; }>[]; }>; }>>>; readonly admit: (current: WorkflowRegionView, proposed: WorkflowRegionProposal) => Maybe<Outcome<void>>; readonly canSkip: (nodeId: string, view: WorkflowRegionView) => Maybe<Outcome<void>>; readonly canRebind: (nodeId: string, input: string, from: WorkflowSlotBinding, to: WorkflowSlotBinding, view: WorkflowRegionView) => Maybe<Outcome<void>>; readonly replay: 'never' \| 'pure-read-only'; readonly clarify?: (view: WorkflowRegionView, root: NativeWorkflowContext) => Maybe<Outcome<void>>; readonly complete: (view: WorkflowRegionView, root: NativeWorkflowContext) => Maybe<Outcome<O>>; }`
- `WorkflowRegionDefinition#admit` · contract callback readonly：`(current: WorkflowRegionView, proposed: WorkflowRegionProposal) => Maybe<Outcome<void>>`；调用：`(current: WorkflowRegionView, proposed: WorkflowRegionProposal): Maybe<StandardWorkflowOutcome<void>>`
- `WorkflowRegionDefinition#canRebind` · contract callback readonly：`(nodeId: string, input: string, from: WorkflowSlotBinding, to: WorkflowSlotBinding, view: WorkflowRegionView) => Maybe<Outcome<void>>`；调用：`(nodeId: string, input: string, from: WorkflowSlotBinding, to: WorkflowSlotBinding, view: WorkflowRegionView): Maybe<StandardWorkflowOutcome<void>>`
- `WorkflowRegionDefinition#canSkip` · contract callback readonly：`(nodeId: string, view: WorkflowRegionView) => Maybe<Outcome<void>>`；调用：`(nodeId: string, view: WorkflowRegionView): Maybe<StandardWorkflowOutcome<void>>`
- `WorkflowRegionDefinition#capabilities` · contract property readonly：`readonly WorkflowCapability[]`
- `WorkflowRegionDefinition#clarify` · contract callback readonly optional：`(view: WorkflowRegionView, root: NativeWorkflowContext) => Maybe<Outcome<void>>`；调用：`(view: WorkflowRegionView, root: NativeWorkflowContext): Maybe<StandardWorkflowOutcome<void>>`
- `WorkflowRegionDefinition#complete` · contract callback readonly：`(view: WorkflowRegionView, root: NativeWorkflowContext) => Maybe<Outcome<O>>`；调用：`(view: WorkflowRegionView, root: NativeWorkflowContext): Maybe<StandardWorkflowOutcome<O>>`
- `WorkflowRegionDefinition#constraints` · contract property readonly：`readonly string[]`
- `WorkflowRegionDefinition#contextSlots` · contract property readonly：`Readonly<Record<string, WorkflowSlot<unknown>>>`
- `WorkflowRegionDefinition#current` · contract callback readonly：`() => boolean`；调用：`(): boolean`
- `WorkflowRegionDefinition#goal` · contract property readonly：`string`
- `WorkflowRegionDefinition#id` · contract property readonly：`string`
- `WorkflowRegionDefinition#knowledge` · contract property readonly：`WorkflowKnowledgePolicy`
- `WorkflowRegionDefinition#layout` · contract property readonly：`readonly (Readonly<{ kind: "anchor"; id: string; node: WorkflowNodeProposal; }> \| Readonly<{ kind: "gap"; id: string; templates: readonly WorkflowNodeProposal[]; seed: readonly string[]; }>)[]`
- `WorkflowRegionDefinition#limits` · contract property readonly：`WorkflowRegionLimits`
- `WorkflowRegionDefinition#optionalKnowledge` · contract property readonly：`readonly EvidenceRequirement<string>[]`
- `WorkflowRegionDefinition#plan` · contract callback readonly：`(view: WorkflowRegionView, root: NativeWorkflowContext) => Maybe<Outcome<Readonly<{ source: "native"; decisionSeq?: number; proposal: WorkflowRegionProposal; }> \| Readonly<{ source: "model"; decisionSeq?: number; proposal: WorkflowRegionProposal; access: Readonly<{ capabilities: readonly string[]; contextSlots: readonly string[]; resultSlots: readonly Readonly<{ node: string; slot: string; }>[]; }>; }>>>`；调用：`(view: WorkflowRegionView, root: NativeWorkflowContext): Maybe<StandardWorkflowOutcome<Readonly<{ source: "native"; decisionSeq?: number; proposal: WorkflowRegionProposal; }> \| Readonly<{ source: "model"; decisionSeq?: number; proposal: WorkflowRegionProposal; access: Readonly<{ capabilities: readonly string[]; contextSlots: readonly string[]; resultSlots: readonly Readonly<{ node: string; slot: string; }>[]; }>; }>>>`
- `WorkflowRegionDefinition#refresh` · contract callback readonly：`(input: I, root: NativeWorkflowContext, previous: WorkflowRegionView \| undefined, writer: WorkflowSlotWriter) => Maybe<Outcome<Readonly<{ changed: readonly string[]; dependencies: readonly EvidenceDependency<string>[]; observations: readonly EvidenceObservation<string, unknown>[]; slotEvidence: Readonly<Record<string, readonly string[]>>; }>>>`；调用：`(input: I, root: NativeWorkflowContext, previous: WorkflowRegionView \| undefined, writer: WorkflowSlotWriter): Maybe<StandardWorkflowOutcome<Readonly<{ changed: readonly string[]; dependencies: readonly EvidenceDependency<string>[]; observations: readonly EvidenceObservation<string, unknown>[]; slotEvidence: Readonly<Record<string, readonly string[]>>; }>>>`
- `WorkflowRegionDefinition#replay` · contract property readonly：`"pure-read-only" \| "never"`
- `WorkflowRegionDefinition#requiredKnowledge` · contract property readonly：`readonly EvidenceRequirement<string>[]`

### WorkflowRegionLimits

- 分类：`type`；声明：`dist/workflow-region-contract.d.ts`
- 职责：单区域在祖先与根约束内的有限结构和扫描上限。
- 类型声明：`interface WorkflowRegionLimits { readonly maxWork: number; readonly maxDescendantDepth: number; readonly maxCandidateBytes: number; readonly maxJsonDepth: number; readonly maxJsonItems: number; readonly maxNodes: number; readonly maxBindings: number; readonly maxEdits: number; readonly maxProjectionBytes: number; }`
- `WorkflowRegionLimits#maxBindings` · contract property readonly：`number`
- `WorkflowRegionLimits#maxCandidateBytes` · contract property readonly：`number`
- `WorkflowRegionLimits#maxDescendantDepth` · contract property readonly：`number`
- `WorkflowRegionLimits#maxEdits` · contract property readonly：`number`
- `WorkflowRegionLimits#maxJsonDepth` · contract property readonly：`number`
- `WorkflowRegionLimits#maxJsonItems` · contract property readonly：`number`
- `WorkflowRegionLimits#maxNodes` · contract property readonly：`number`
- `WorkflowRegionLimits#maxProjectionBytes` · contract property readonly：`number`
- `WorkflowRegionLimits#maxWork` · contract property readonly：`number`

### WorkflowRegionProposal

- 分类：`type`；声明：`dist/workflow-region-contract.d.ts`
- 职责：与实际运行、区域及事实版本关联的编辑批次。
- 类型声明：`interface WorkflowRegionProposal { readonly runId: string; readonly regionId: string; readonly planRevision: number; readonly factRevision: number; readonly edits: readonly WorkflowEdit[]; readonly action: 'continue' \| 'finish' \| 'clarify' \| 'stop'; }`
- `WorkflowRegionProposal#action` · contract property readonly：`"clarify" \| "continue" \| "finish" \| "stop"`
- `WorkflowRegionProposal#edits` · contract property readonly：`readonly WorkflowEdit[]`
- `WorkflowRegionProposal#factRevision` · contract property readonly：`number`
- `WorkflowRegionProposal#planRevision` · contract property readonly：`number`
- `WorkflowRegionProposal#regionId` · contract property readonly：`string`
- `WorkflowRegionProposal#runId` · contract property readonly：`string`

### WorkflowRegionView

- 分类：`type`；声明：`dist/workflow-region-contract.d.ts`
- 职责：当前区域已允许的名称、实际结果与有限借用读取器。
- 类型声明：`interface WorkflowRegionView extends WorkflowContextView { readonly regionId: string; readonly slots: readonly string[]; readonly results: readonly Readonly<{ node: string; slots: readonly string[]; }>[]; readonly reader: WorkflowSlotReader; }`
- `WorkflowRegionView#capabilities` · contract property readonly：`readonly string[]`
- `WorkflowRegionView#constraints` · contract property readonly：`readonly string[]`
- `WorkflowRegionView#factRevision` · contract property readonly：`number`
- `WorkflowRegionView#feedbackRevision` · contract property readonly：`number`
- `WorkflowRegionView#goal` · contract property readonly：`string`
- `WorkflowRegionView#knowledge` · contract property readonly：`EvidenceResolution<string, unknown> \| undefined`
- `WorkflowRegionView#planRevision` · contract property readonly optional：`number`
- `WorkflowRegionView#progress` · contract property readonly：`readonly Readonly<{ instanceId: string; definitionId: string; state: "pending" \| "running" \| "accepted" \| "rejected" \| "skipped" \| "stale" \| "unknown" \| "removed"; }>[]`
- `WorkflowRegionView#reader` · contract property readonly：`WorkflowSlotReader`
- `WorkflowRegionView#regionId` · contract property readonly：`string`
- `WorkflowRegionView#remaining` · contract property readonly：`Readonly<{ calls: number; steps: number; maxDescendantDepth: number; work: number; events: number; activeMs: number; wallMs?: number; localWork: number; }>`
- `WorkflowRegionView#results` · contract property readonly：`readonly Readonly<{ node: string; slots: readonly string[]; }>[]`
- `WorkflowRegionView#runId` · contract property readonly：`string`
- `WorkflowRegionView#scopeId` · contract property readonly：`string`
- `WorkflowRegionView#slots` · contract property readonly：`readonly string[]`
- `WorkflowRegionView#stage` · contract property readonly：`string`

### WorkflowReply

- 分类：`type`；声明：`dist/standard-external-workflow.d.ts`
- 职责：外部子运行、作用域与实际结果。
- 类型声明：`interface WorkflowReply extends WorkflowIdentity { readonly correlation: string; readonly parentRun: string; readonly parentScope: string; readonly childRun: string; readonly childScope: string; readonly outcome: StandardWorkflowOutcome<StandardJsonValue>; }`
- `WorkflowReply#childRun` · contract property readonly：`string`
- `WorkflowReply#childScope` · contract property readonly：`string`
- `WorkflowReply#contract` · contract property readonly：`string`
- `WorkflowReply#correlation` · contract property readonly：`string`
- `WorkflowReply#outcome` · contract property readonly：`StandardWorkflowOutcome<StandardJsonValue>`
- `WorkflowReply#packagePin` · contract property readonly：`string`
- `WorkflowReply#parentRun` · contract property readonly：`string`
- `WorkflowReply#parentScope` · contract property readonly：`string`
- `WorkflowReply#revision` · contract property readonly：`string`

### WorkflowRoutes

- 分类：`type`；声明：`dist/native-workflow-composition.d.ts`
- 职责：以普通 TypeScript 函数显式声明全部结果分支，无中央 FunctionRef/Target。
- 类型声明：`type WorkflowRoutes<T, R> = Readonly<Record<Status, (outcome: Result<T>) => R \| Promise<R>>>`
- `WorkflowRoutes#ASK` · contract callback readonly：`(outcome: Result<T>) => R \| Promise<R>`；调用：`(outcome: Result<T>): R \| Promise<R>`
- `WorkflowRoutes#COMPLETE` · contract callback readonly：`(outcome: Result<T>) => R \| Promise<R>`；调用：`(outcome: Result<T>): R \| Promise<R>`
- `WorkflowRoutes#FAILED` · contract callback readonly：`(outcome: Result<T>) => R \| Promise<R>`；调用：`(outcome: Result<T>): R \| Promise<R>`
- `WorkflowRoutes#REJECT` · contract callback readonly：`(outcome: Result<T>) => R \| Promise<R>`；调用：`(outcome: Result<T>): R \| Promise<R>`
- `WorkflowRoutes#UNKNOWN` · contract callback readonly：`(outcome: Result<T>) => R \| Promise<R>`；调用：`(outcome: Result<T>): R \| Promise<R>`
- `WorkflowRoutes#WAIT` · contract callback readonly：`(outcome: Result<T>) => R \| Promise<R>`；调用：`(outcome: Result<T>): R \| Promise<R>`

### WorkflowSlot

- 分类：`type`；声明：`dist/workflow-slots.d.ts`
- 职责：模块分配的原生值类型身份；同名不表示同一类型能力。
- 类型声明：`interface WorkflowSlot<T> { readonly id: string; readonly accepts: (value: unknown) => value is T; }`
- `WorkflowSlot#accepts` · contract callback readonly：`(value: unknown) => value is T`；调用：`(value: unknown): value is T`
- `WorkflowSlot#id` · contract property readonly：`string`

### WorkflowSlotBinding

- 分类：`type`；声明：`dist/workflow-region-contract.d.ts`
- 职责：具名输入的有限提案引用，不携带原生值或私有 token。
- 类型声明：`type WorkflowSlotBinding = Readonly<{ kind: 'literal'; value: J; }> \| Readonly<{ kind: 'context'; slot: string; }> \| Readonly<{ kind: 'result'; node: string; slot: string; }>`
- `WorkflowSlotBinding#kind` · contract property：`"result" \| "literal" \| "context"`

### WorkflowSlotReader

- 分类：`type`；声明：`dist/workflow-slots.d.ts`
- 职责：仅在本次同步输入/投影回调内借用的具名原生值读取器。
- 类型声明：`interface WorkflowSlotReader { read<T>(name: string, slot: WorkflowSlot<T>): Outcome<T>; }`
- `WorkflowSlotReader#read` · contract method：`<T>(name: string, slot: WorkflowSlot<T>) => Outcome<T>`；调用：`<T>(name: string, slot: WorkflowSlot<T>): Outcome<T>`

### WorkflowSlotWriter

- 分类：`type`；声明：`dist/workflow-slots.d.ts`
- 职责：仅在本次同步输出回调内借用的暂存写入器，不直接发布结果。
- 类型声明：`interface WorkflowSlotWriter { put<T>(name: string, slot: WorkflowSlot<T>, value: NoInfer<T>): Outcome<void>; }`
- `WorkflowSlotWriter#put` · contract method：`<T>(name: string, slot: WorkflowSlot<T>, value: NoInfer<T>) => Outcome<void>`；调用：`<T>(name: string, slot: WorkflowSlot<T>, value: NoInfer<T>): Outcome<void>`

### WorkflowTerminalContext

- 分类：`type`；声明：`dist/workflow-managed-contract.d.ts`
- 职责：已预留的只读终止观察窗口，不提供普通业务调用入口。
- 类型声明：`interface WorkflowTerminalContext { readonly signal: AbortSignal; read<T>(action: (signal: AbortSignal) => Maybe<Outcome<T>>): Promise<Outcome<T>>; }`
- `WorkflowTerminalContext#read` · contract method：`<T>(action: (signal: AbortSignal) => Maybe<Outcome<T>>) => Promise<Outcome<T>>`；调用：`<T>(action: (signal: AbortSignal) => Maybe<Outcome<T>>): Promise<Outcome<T>>`
- `WorkflowTerminalContext#signal` · contract property readonly：`AbortSignal`

### WorkflowTransport

- 分类：`type`；声明：`dist/standard-external-workflow.d.ts`
- 职责：可信宿主提供的有界请求响应传输；不保证远端效果取消。
- 调用签名：`(request: WorkflowCall, signal: AbortSignal): Promise<unknown>`
- 类型声明：`type WorkflowTransport = (request: WorkflowCall, signal: AbortSignal) => Promise<unknown>`

### XStateWorkflowElement

- 分类：`standard-element`；声明：`dist/standard-workflow.d.ts`
- 职责：XState v5 标准 Workflow Element。 从真实 actor logic 派生 Input 与已完成 Output 类型，防止弱化 TS 类型检查。
- 获取方式：public constructor / new
- 构造声明：`<Logic extends AnyActorLogic, Output>(logic: Logic, mapOutput: (output: OutputFrom<Logic>) => StandardWorkflowOutcome<Output>): XStateWorkflowElement<Logic, Output>`
- `XStateWorkflowElement#run` · instance method：`(input: InputFrom<Logic>) => Promise<StandardWorkflowOutcome<Output>>`；调用：`(input: InputFrom<Logic>): Promise<StandardWorkflowOutcome<Output>>`
- `XStateWorkflowElement#runIn` · instance method：`(input: (scope: NativeWorkflowContext) => InputFrom<Logic>, root: NativeWorkflowContext, options: WorkflowActorOptions<SnapshotFrom<Logic>>) => Promise<StandardWorkflowOutcome<Output>>`；调用：`(input: (scope: NativeWorkflowContext) => InputFrom<Logic>, root: NativeWorkflowContext, options: WorkflowActorOptions<SnapshotFrom<Logic>>): Promise<StandardWorkflowOutcome<Output>>`

## structured-data

[适用场景、限制与示例](capabilities/structured-data.md)

### JsonReader

- 分类：`standard-element`；声明：`dist/standard-files.d.ts`
- 职责：应用级 JSON Reader Element，可在不同资源间复用同一实例。
- 获取方式：public constructor / new
- 构造声明：`(): JsonReader`
- `JsonReader#read` · instance method：`(source: string) => StandardFileOutcome<StandardJsonValue>`；调用：`(source: string): StandardFileOutcome<StandardJsonValue>`
- `JsonReader#write` · instance method：`(value: StandardJsonValue) => StandardFileOutcome<string>`；调用：`(value: StandardJsonValue): StandardFileOutcome<string>`

### readJson

- 分类：`function`；声明：`dist/standard-files.d.ts`
- 职责：Module 级公开 Function，不需要包装成一个无业务意义的 Class。
- 调用签名：`(source: string): StandardFileOutcome<StandardJsonValue>`

### readYaml

- 分类：`function`；声明：`dist/standard-files.d.ts`
- 职责：有界 YAML 文本解析；不读取文件。
- 调用签名：`(source: string): StandardFileOutcome<StandardJsonValue>`

### StandardFileOutcome

- 分类：`type`；声明：`dist/standard-files.d.ts`
- 职责：文本解析或序列化的成功、未知与失败。
- 类型声明：`type StandardFileOutcome<T> = { readonly kind: 'SUCCEEDED'; readonly value: T; } \| { readonly kind: 'UNKNOWN'; readonly unknownReason: { readonly code: string; readonly message: string; }; } \| { readonly kind: 'FAILED'; readonly failure: { readonly code: string; readonly message: string; }; }`
- `StandardFileOutcome#kind` · contract property readonly：`"UNKNOWN" \| "FAILED" \| "SUCCEEDED"`

### StandardJsonValue

- 分类：`type`；声明：`dist/standard-files.d.ts`
- 职责：可复用 Standard 负责解析业务数据，不赋予 SDK 业务文件读写权限。
- 类型声明：`type StandardJsonValue = null \| boolean \| number \| string \| readonly StandardJsonValue[] \| { readonly [key: string]: StandardJsonValue; }`

### writeJson

- 分类：`function`；声明：`dist/standard-files.d.ts`
- 职责：将结构化值序列化为 JSON 文本。
- 调用签名：`(value: StandardJsonValue): StandardFileOutcome<string>`

### writeYaml

- 分类：`function`；声明：`dist/standard-files.d.ts`
- 职责：将结构化值序列化为 YAML 文本。
- 调用签名：`(value: StandardJsonValue): StandardFileOutcome<string>`

### YamlReader

- 分类：`standard-element`；声明：`dist/standard-files.d.ts`
- 职责：应用级 YAML Reader Element，基于 yaml 而非手工解析。
- 获取方式：public constructor / new
- 构造声明：`(): YamlReader`
- `YamlReader#read` · instance method：`(source: string) => StandardFileOutcome<StandardJsonValue>`；调用：`(source: string): StandardFileOutcome<StandardJsonValue>`
- `YamlReader#write` · instance method：`(value: StandardJsonValue) => StandardFileOutcome<string>`；调用：`(value: StandardJsonValue): StandardFileOutcome<string>`

## query

[适用场景、限制与示例](capabilities/query.md)

### BoundedQueryElement

- 分类：`standard-element`；声明：`dist/standard-query.d.ts`
- 职责：同步、无副作用的 Standard 查询封装；领域过滤条件来自可信生成期业务代码。 保留调用方源顺序，不隐式排序，也不将截断的候选列表视为完备结论。
- 获取方式：public constructor / new
- 构造声明：`(): BoundedQueryElement`
- `BoundedQueryElement#select` · instance method：`<T>(source: readonly T[], predicate: (item: T) => boolean, limits: BoundedQueryLimits) => BoundedQueryResult<T>`；调用：`<T>(source: readonly T[], predicate: (item: T) => boolean, limits: BoundedQueryLimits): BoundedQueryResult<T>`

### BoundedQueryLimits

- 分类：`type`；声明：`dist/standard-query.d.ts`
- 职责：有界查询预算由调用方设定；SDK 不规定领域数据的 Schema 或适用性。
- 类型声明：`interface BoundedQueryLimits { readonly maxVisited: number; readonly maxReturned: number; }`
- `BoundedQueryLimits#maxReturned` · contract property readonly：`number`
- `BoundedQueryLimits#maxVisited` · contract property readonly：`number`

### BoundedQueryResult

- 分类：`type`；声明：`dist/standard-query.d.ts`
- 职责：complete 表示所有输入记录均已判断；部分结果不可当作完整事实。
- 类型声明：`interface BoundedQueryResult<T> { readonly items: readonly T[]; readonly visited: number; readonly complete: boolean; readonly truncated: boolean; readonly truncationReason?: BoundedQueryTruncationReason; }`
- `BoundedQueryResult#complete` · contract property readonly：`boolean`
- `BoundedQueryResult#items` · contract property readonly：`readonly T[]`
- `BoundedQueryResult#truncated` · contract property readonly：`boolean`
- `BoundedQueryResult#truncationReason` · contract property readonly optional：`BoundedQueryTruncationReason`
- `BoundedQueryResult#visited` · contract property readonly：`number`

### BoundedQueryTruncationReason

- 分类：`type`；声明：`dist/standard-query.d.ts`
- 职责：查询截断的预算原因。
- 类型声明：`type BoundedQueryTruncationReason = 'VISIT_LIMIT' \| 'RESULT_LIMIT'`

### GraphPath

- 分类：`type`；声明：`dist/standard-vector-graph.d.ts`
- 职责：节点及边类型组成的路径。
- 类型声明：`interface GraphPath { readonly nodes: readonly string[]; readonly edgeTypes: readonly string[]; }`
- `GraphPath#edgeTypes` · contract property readonly：`readonly string[]`
- `GraphPath#nodes` · contract property readonly：`readonly string[]`

### GraphQueryElement

- 分类：`standard-element`；声明：`dist/standard-vector-graph.d.ts`
- 职责：有向类型关系图的有限 BFS；每个节点最多产出一条最短发现路径。
- 获取方式：public constructor / new
- 构造声明：`(): GraphQueryElement`
- `GraphQueryElement#search` · instance method：`(edges: readonly TypedGraphEdge[], options: GraphQueryOptions) => GraphQueryResult`；调用：`(edges: readonly TypedGraphEdge[], options: GraphQueryOptions): GraphQueryResult`

### GraphQueryLimits

- 分类：`type`；声明：`dist/standard-vector-graph.d.ts`
- 职责：图查询的深度、访问及结果限额。
- 类型声明：`interface GraphQueryLimits { readonly maxDepth: number; readonly maxVisited: number; readonly maxReturned: number; }`
- `GraphQueryLimits#maxDepth` · contract property readonly：`number`
- `GraphQueryLimits#maxReturned` · contract property readonly：`number`
- `GraphQueryLimits#maxVisited` · contract property readonly：`number`

### GraphQueryOptions

- 分类：`type`；声明：`dist/standard-vector-graph.d.ts`
- 职责：图查询的起点、方向和可选目标。
- 类型声明：`interface GraphQueryOptions { readonly start: string; readonly target?: string; readonly direction: 'OUT' \| 'IN' \| 'BOTH'; readonly relationTypes?: readonly string[]; readonly limits: GraphQueryLimits; }`
- `GraphQueryOptions#direction` · contract property readonly：`"OUT" \| "IN" \| "BOTH"`
- `GraphQueryOptions#limits` · contract property readonly：`GraphQueryLimits`
- `GraphQueryOptions#relationTypes` · contract property readonly optional：`readonly string[]`
- `GraphQueryOptions#start` · contract property readonly：`string`
- `GraphQueryOptions#target` · contract property readonly optional：`string`

### GraphQueryResult

- 分类：`type`；声明：`dist/standard-vector-graph.d.ts`
- 职责：有限图路径及完整性。
- 类型声明：`interface GraphQueryResult { readonly paths: readonly GraphPath[]; readonly visited: number; readonly complete: boolean; readonly truncated: boolean; readonly truncationReason?: 'VISIT_LIMIT' \| 'RESULT_LIMIT'; }`
- `GraphQueryResult#complete` · contract property readonly：`boolean`
- `GraphQueryResult#paths` · contract property readonly：`readonly GraphPath[]`
- `GraphQueryResult#truncated` · contract property readonly：`boolean`
- `GraphQueryResult#truncationReason` · contract property readonly optional：`"VISIT_LIMIT" \| "RESULT_LIMIT"`
- `GraphQueryResult#visited` · contract property readonly：`number`

### TypedGraphEdge

- 分类：`type`；声明：`dist/standard-vector-graph.d.ts`
- 职责：有向带类型的图关系。
- 类型声明：`interface TypedGraphEdge { readonly from: string; readonly to: string; readonly type: string; }`
- `TypedGraphEdge#from` · contract property readonly：`string`
- `TypedGraphEdge#to` · contract property readonly：`string`
- `TypedGraphEdge#type` · contract property readonly：`string`

### VectorCandidate

- 分类：`type`；声明：`dist/standard-vector-graph.d.ts`
- 职责：领域选择由调用方负责；SDK 不定义候选记录或业务 Scope 的 Schema。
- 类型声明：`interface VectorCandidate<T> { readonly id: string; readonly vector: readonly number[]; readonly item: T; }`
- `VectorCandidate#id` · contract property readonly：`string`
- `VectorCandidate#item` · contract property readonly：`T`
- `VectorCandidate#vector` · contract property readonly：`readonly number[]`

### VectorMatch

- 分类：`type`；声明：`dist/standard-vector-graph.d.ts`
- 职责：一个实际向量匹配及距离。
- 类型声明：`interface VectorMatch<T> { readonly id: string; readonly item: T; readonly distance: number; }`
- `VectorMatch#distance` · contract property readonly：`number`
- `VectorMatch#id` · contract property readonly：`string`
- `VectorMatch#item` · contract property readonly：`T`

### VectorQueryElement

- 分类：`standard-element`；声明：`dist/standard-vector-graph.d.ts`
- 职责：有限内存 Top-K；可信同步 Scope 不得改变源成员及顺序或 item 的业务属性，不是安全沙箱。
- 获取方式：public constructor / new
- 构造声明：`(): VectorQueryElement`
- `VectorQueryElement#search` · instance method：`<T>(source: readonly VectorCandidate<T>[], query: readonly number[], inScope: (item: T) => boolean, options: VectorQueryOptions) => VectorQueryResult<T>`；调用：`<T>(source: readonly VectorCandidate<T>[], query: readonly number[], inScope: (item: T) => boolean, options: VectorQueryOptions): VectorQueryResult<T>`

### VectorQueryOptions

- 分类：`type`；声明：`dist/standard-vector-graph.d.ts`
- 职责：向量度量、维度及查询限制。
- 类型声明：`interface VectorQueryOptions { readonly topK: number; readonly maxVisited: number; readonly dimension: number; readonly metric: 'COSINE' \| 'L2'; }`
- `VectorQueryOptions#dimension` · contract property readonly：`number`
- `VectorQueryOptions#maxVisited` · contract property readonly：`number`
- `VectorQueryOptions#metric` · contract property readonly：`"COSINE" \| "L2"`
- `VectorQueryOptions#topK` · contract property readonly：`number`

### VectorQueryResult

- 分类：`type`；声明：`dist/standard-vector-graph.d.ts`
- 职责：有限向量检索的匹配与完整性。
- 类型声明：`interface VectorQueryResult<T> { readonly matches: readonly VectorMatch<T>[]; readonly visited: number; readonly complete: boolean; readonly truncated: boolean; readonly truncationReason?: 'VISIT_LIMIT' \| 'RESULT_LIMIT'; }`
- `VectorQueryResult#complete` · contract property readonly：`boolean`
- `VectorQueryResult#matches` · contract property readonly：`readonly VectorMatch<T>[]`
- `VectorQueryResult#truncated` · contract property readonly：`boolean`
- `VectorQueryResult#truncationReason` · contract property readonly optional：`"VISIT_LIMIT" \| "RESULT_LIMIT"`
- `VectorQueryResult#visited` · contract property readonly：`number`

## database

[适用场景、限制与示例](capabilities/database.md)

### SQLiteDatabaseElement

- 分类：`standard-element`；声明：`dist/standard-sqlite.d.ts`
- 职责：普通 Standard Element；业务实例显式拥有连接，KDP 不创建全局数据库。
- 获取方式：public constructor / new
- 构造声明：`(path: string, options?: SQLiteDatabaseOptions): SQLiteDatabaseElement`
- `SQLiteDatabaseElement#close` · instance method：`() => void`；调用：`(): void`
- `SQLiteDatabaseElement#select` · instance method：`<T>(sql: string, parameters: readonly SQLiteScalar[], limit: number) => readonly T[]`；调用：`<T>(sql: string, parameters: readonly SQLiteScalar[], limit: number): readonly T[]`
- `SQLiteDatabaseElement#transaction` · instance method：`<T>(work: (tx: SQLiteTransaction) => T & SQLiteNonThenable<T>) => T`；调用：`<T>(work: (tx: SQLiteTransaction) => T & SQLiteNonThenable<T>): T`

### SQLiteDatabaseError

- 分类：`error`；声明：`dist/standard-sqlite.d.ts`
- 职责：SDK 只暴露脱敏错误码和操作阶段，不打印路径、SQL 或绑定参数。
- 获取方式：public constructor / new
- 构造声明：`(code: SQLiteErrorCode, stage: string, details?: SQLiteTerminalFailureDetails, options?: ErrorOptions): SQLiteDatabaseError`
- `SQLiteDatabaseError#code` · instance property readonly：`SQLiteErrorCode`
- `SQLiteDatabaseError#primaryCode` · instance property readonly optional：`SQLiteFailureOrigin`
- `SQLiteDatabaseError#rollbackCode` · instance property readonly optional：`SQLiteErrorCode`
- `SQLiteDatabaseError#stage` · instance property readonly：`string`

### SQLiteDatabaseOptions

- 分类：`type`；声明：`dist/standard-sqlite.d.ts`
- 职责：打开数据库的只读及等待选项。
- 类型声明：`interface SQLiteDatabaseOptions { readonly readOnly?: boolean; readonly busyTimeoutMs?: number; }`
- `SQLiteDatabaseOptions#busyTimeoutMs` · contract property readonly optional：`number`
- `SQLiteDatabaseOptions#readOnly` · contract property readonly optional：`boolean`

### SQLiteErrorCode

- 分类：`type`；声明：`dist/standard-sqlite.d.ts`
- 职责：稳定的数据库错误分类。
- 类型声明：`type SQLiteErrorCode = 'INVALID_INPUT' \| 'CLOSED' \| 'BUSY' \| 'LOCKED' \| 'READONLY' \| 'CONSTRAINT' \| 'IO' \| 'OPEN' \| 'AUTH' \| 'SQL' \| 'REENTRANT' \| 'INACTIVE_TX' \| 'ASYNC_TX' \| 'LIMIT' \| 'COMMIT_UNKNOWN' \| 'ROLLBACK_FAILED'`

### SQLiteFailureOrigin

- 分类：`type`；声明：`dist/standard-sqlite.d.ts`
- 职责：终态复合故障的起因：SDK 归类码，或业务回调自身的失败。
- 类型声明：`type SQLiteFailureOrigin = SQLiteErrorCode \| 'BUSINESS'`

### SQLiteNonThenable

- 分类：`type`；声明：`dist/standard-sqlite.d.ts`
- 职责：同步事务回调的非异步结果类型。
- 类型声明：`type SQLiteNonThenable<T> = T extends PromiseLike<unknown> ? never : T`

### SQLiteScalar

- 分类：`type`；声明：`dist/standard-sqlite.d.ts`
- 职责：数据库参数的标量值域。
- 类型声明：`type SQLiteScalar = string \| number \| bigint \| Uint8Array \| null`

### SQLiteTerminalFailureDetails

- 分类：`type`；声明：`dist/standard-sqlite.d.ts`
- 职责：数据库终态失败的脱敏详情。
- 类型声明：`interface SQLiteTerminalFailureDetails { readonly primaryCode?: SQLiteFailureOrigin; readonly rollbackCode?: SQLiteErrorCode; }`
- `SQLiteTerminalFailureDetails#primaryCode` · contract property readonly optional：`SQLiteFailureOrigin`
- `SQLiteTerminalFailureDetails#rollbackCode` · contract property readonly optional：`SQLiteErrorCode`

### SQLiteTransaction

- 分类：`type`；声明：`dist/standard-sqlite.d.ts`
- 职责：本次同步事务的借用操作接口。
- 类型声明：`interface SQLiteTransaction { readonly active: boolean; run(sql: string, parameters: readonly SQLiteScalar[]): { changes: number; }; get<T>(sql: string, parameters: readonly SQLiteScalar[]): T \| undefined; }`
- `SQLiteTransaction#active` · contract property readonly：`boolean`
- `SQLiteTransaction#get` · contract method：`<T>(sql: string, parameters: readonly SQLiteScalar[]) => T \| undefined`；调用：`<T>(sql: string, parameters: readonly SQLiteScalar[]): T \| undefined`
- `SQLiteTransaction#run` · contract method：`(sql: string, parameters: readonly SQLiteScalar[]) => { changes: number; }`；调用：`(sql: string, parameters: readonly SQLiteScalar[]): { changes: number; }`

## expression

[适用场景、限制与示例](capabilities/expression.md)

### BoundedExpressionElement

- 分类：`standard-element`；声明：`dist/standard-expression.d.ts`
- 职责：仅计算有限纯 JSON 表达式，不执行领域代码、不验证 Package。
- 获取方式：public constructor / new
- 构造声明：`(): BoundedExpressionElement`
- `BoundedExpressionElement#evaluate` · instance method：`(astJson: string, inputJson: string, options?: Partial<ExpressionLimits>) => ExpressionScalar`；调用：`(astJson: string, inputJson: string, options?: Partial<ExpressionLimits>): ExpressionScalar`

### ExpressionLimits

- 分类：`type`；声明：`dist/standard-expression.d.ts`
- 职责：表达式输入、节点、深度和运算限制。
- 类型声明：`interface ExpressionLimits { readonly maxAstNodes: number; readonly maxAstDepth: number; readonly maxInputBytes: number; readonly maxOperations: number; readonly maxPathSegments: number; readonly maxStringBytes: number; }`
- `ExpressionLimits#maxAstDepth` · contract property readonly：`number`
- `ExpressionLimits#maxAstNodes` · contract property readonly：`number`
- `ExpressionLimits#maxInputBytes` · contract property readonly：`number`
- `ExpressionLimits#maxOperations` · contract property readonly：`number`
- `ExpressionLimits#maxPathSegments` · contract property readonly：`number`
- `ExpressionLimits#maxStringBytes` · contract property readonly：`number`

### ExpressionScalar

- 分类：`type`；声明：`dist/standard-expression.d.ts`
- 职责：有限表达式的标量结果。
- 类型声明：`type ExpressionScalar = string \| number \| boolean \| null`

## cli

[适用场景、限制与示例](capabilities/cli.md)

### CliElement

- 分类：`standard-element`；声明：`dist/standard-cli.d.ts`
- 职责：可信前台 CLI 的通用执行 Element：无 shell、超时、stdout/stderr 合计字节限制和脱敏错误。 Linux 负责启动的进程组，其他平台仅负责直接子进程；不保证清理逃离进程组的后代。 调用方负责选择可信可执行文件、参数、权限、输入输出验证和业务结果；非沙箱或授权器。
- 获取方式：public constructor / new
- 构造声明：`(timeoutMs?: number, maxOutputBytes?: number): CliElement`
- `CliElement#run` · instance method：`(file: string, args: readonly string[], options?: CliRunOptions) => Promise<string>`；调用：`(file: string, args: readonly string[], options?: CliRunOptions): Promise<string>`

### CliRunOptions

- 分类：`type`；声明：`dist/standard-cli.d.ts`
- 职责：可信调用方可选的前台命令输入及取消；输入按 UTF-8 字节限制。
- 类型声明：`interface CliRunOptions { readonly stdin?: string; readonly signal?: AbortSignal; readonly maxInputBytes?: number; }`
- `CliRunOptions#maxInputBytes` · contract property readonly optional：`number`
- `CliRunOptions#signal` · contract property readonly optional：`AbortSignal`
- `CliRunOptions#stdin` · contract property readonly optional：`string`

## http

[适用场景、限制与示例](capabilities/http.md)

### HttpElement

- 分类：`standard-element`；声明：`dist/standard-http.d.ts`
- 职责：通用有界 HTTP Element；由宿主选择可信端点，不重试、不跟随重定向。
- 获取方式：public constructor / new
- 构造声明：`(limits: HttpLimits): HttpElement`
- `HttpElement#request` · instance method：`(input: HttpRequest, signal?: AbortSignal) => Promise<HttpResponse>`；调用：`(input: HttpRequest, signal?: AbortSignal): Promise<HttpResponse>`

### HttpLimits

- 分类：`type`；声明：`dist/standard-http.d.ts`
- 职责：通用 HTTP 调用的有限字节、时间及可信端点策略。
- 类型声明：`interface HttpLimits { readonly requestBytes: number; readonly responseBytes: number; readonly timeoutMs: number; readonly allowTrustedHttp?: boolean; }`
- `HttpLimits#allowTrustedHttp` · contract property readonly optional：`boolean`
- `HttpLimits#requestBytes` · contract property readonly：`number`
- `HttpLimits#responseBytes` · contract property readonly：`number`
- `HttpLimits#timeoutMs` · contract property readonly：`number`

### HttpRequest

- 分类：`type`；声明：`dist/standard-http.d.ts`
- 职责：由可信宿主指定的 HTTP 请求。
- 类型声明：`interface HttpRequest { readonly url: string; readonly method: 'GET' \| 'POST'; readonly headers?: Readonly<Record<string, string>>; readonly body?: string; }`
- `HttpRequest#body` · contract property readonly optional：`string`
- `HttpRequest#headers` · contract property readonly optional：`Readonly<Record<string, string>>`
- `HttpRequest#method` · contract property readonly：`"GET" \| "POST"`
- `HttpRequest#url` · contract property readonly：`string`

### HttpResponse

- 分类：`type`；声明：`dist/standard-http.d.ts`
- 职责：实际 HTTP 状态与有界 UTF-8 响应；非成功状态不等于传输失败。
- 类型声明：`interface HttpResponse { readonly status: number; readonly body: string; }`
- `HttpResponse#body` · contract property readonly：`string`
- `HttpResponse#status` · contract property readonly：`number`

## semantic-interaction

[适用场景、限制与示例](capabilities/semantic-interaction.md)

### CandidateAssessment

- 分类：`type`；声明：`dist/standard-candidates.d.ts`
- 职责：领域对候选合法性的判断。
- 类型声明：`type CandidateAssessment = Readonly<{ status: 'eligible'; }> \| Readonly<{ status: 'excluded' \| 'unknown' \| 'failed'; reason: string; }>`
- `CandidateAssessment#status` · contract property：`"unknown" \| "failed" \| "eligible" \| "excluded"`

### CandidateEntry

- 分类：`type`；声明：`dist/standard-candidates.d.ts`
- 职责：领域候选及其来源范围和版本。
- 类型声明：`interface CandidateEntry<T> { readonly id: string; readonly scope: string; readonly revision: string; readonly value: T; }`
- `CandidateEntry#id` · contract property readonly：`string`
- `CandidateEntry#revision` · contract property readonly：`string`
- `CandidateEntry#scope` · contract property readonly：`string`
- `CandidateEntry#value` · contract property readonly：`T`

### CandidatePreparation

- 分类：`type`；声明：`dist/standard-candidates.d.ts`
- 职责：有限候选组织、完整性及显示内容。
- 类型声明：`type CandidatePreparation<T> = Readonly<{ status: 'failed'; complete: false; reason: FailureCode; }> \| Readonly<{ status: 'available' \| 'empty' \| 'unknown'; complete: boolean; visited: number; scope: string; revision: string; entries: readonly CandidateEntry<T>[]; options: readonly InteractionCandidate[]; comparison: Comparison; issues: readonly Readonly<{ id: string; status: 'excluded' \| 'unknown'; reason: string; }>[]; incompleteReasons: readonly IncompleteReason[]; }>`
- `CandidatePreparation#complete` · contract property：`boolean`
- `CandidatePreparation#status` · contract property：`"unknown" \| "failed" \| "available" \| "empty"`

### CandidateProjection

- 分类：`type`；声明：`dist/standard-candidates.d.ts`
- 职责：候选显示投影；不授予权限。
- 类型声明：`interface CandidateProjection { readonly label: string; readonly reason?: string; readonly scope?: string; readonly priority: number; readonly recommended?: boolean; readonly cells: readonly string[]; }`
- `CandidateProjection#cells` · contract property readonly：`readonly string[]`
- `CandidateProjection#label` · contract property readonly：`string`
- `CandidateProjection#priority` · contract property readonly：`number`
- `CandidateProjection#reason` · contract property readonly optional：`string`
- `CandidateProjection#recommended` · contract property readonly optional：`boolean`
- `CandidateProjection#scope` · contract property readonly optional：`string`

### CandidateSource

- 分类：`type`；声明：`dist/standard-candidates.d.ts`
- 职责：实际候选集的来源状态。
- 类型声明：`type CandidateSource<T> = Readonly<{ scope: string; revision: string; }> & (Readonly<{ status: 'complete' \| 'incomplete'; entries: readonly CandidateEntry<T>[]; }> \| Readonly<{ status: 'failed'; }>)`
- `CandidateSource#revision` · contract property：`string`
- `CandidateSource#scope` · contract property：`string`
- `CandidateSource#status` · contract property：`"failed" \| "complete" \| "incomplete"`

### ClarificationElement

- 分类：`standard-element`；声明：`dist/standard-clarification.d.ts`
- 职责：一次不可变澄清准备；由 InteractionElement 绑定实际发布和有效响应，不拥有交互生命周期。
- 获取方式：仅 factory / 不可直接 new
- `ClarificationElement.prepare` · static method：`<K extends string, E extends string, V>(evidence: EvidenceResolution<E, V>, selection: DecisionSelection<K>, template: Omit<InteractionPromptSpec, "fields">, fields: readonly ClarificationField<E, V>[]) => ClarificationPreparation<E>`；调用：`<K extends string, E extends string, V>(evidence: EvidenceResolution<E, V>, selection: DecisionSelection<K>, template: Omit<InteractionPromptSpec, "fields">, fields: readonly ClarificationField<E, V>[]): ClarificationPreparation<E>`

### ClarificationField

- 分类：`type`；声明：`dist/standard-clarification.d.ts`
- 职责：领域字段与证据键的显式映射。
- 类型声明：`interface ClarificationField<E extends string, V> { readonly field: InteractionField; readonly evidenceKey: E; readonly applicable: DecisionCondition; readonly confirmation: 'accepted' \| 'user'; readonly projectPrefill?: (observation: Known<E, V>) => Prefill \| undefined; readonly candidates?: Readonly<{ current: Readonly<{ scope: string; revision: string; }>; result: CandidatePreparation<unknown>; }>; }`
- `ClarificationField#applicable` · contract property readonly：`DecisionCondition`
- `ClarificationField#candidates` · contract property readonly optional：`Readonly<{ current: Readonly<{ scope: string; revision: string; }>; result: CandidatePreparation<unknown>; }>`
- `ClarificationField#confirmation` · contract property readonly：`"user" \| "accepted"`
- `ClarificationField#evidenceKey` · contract property readonly：`E`
- `ClarificationField#field` · contract property readonly：`InteractionField`
- `ClarificationField#projectPrefill` · contract callback readonly optional：`(observation: Known<E, V>) => Prefill \| undefined`；调用：`(observation: Readonly<{ key: E; origin: EvidenceOrigin; source: Readonly<{ id: string; scope: string; revision: string; validity?: Readonly<{ from: number; until: number; }>; }>; }> & Readonly<{ state: "known"; value: V; }>): { readonly value: Value; readonly source: string; } \| undefined`

### ClarificationPreparation

- 分类：`type`；声明：`dist/standard-clarification.d.ts`
- 职责：当前证据及决策对应的澄清准备；表单仅由交互实例实际发布。
- 类型声明：`type ClarificationPreparation<E extends string> = Readonly<{ status: 'failed'; reason: 'LIMIT' \| 'INVALID_MAPPING' \| 'EVIDENCE_FAILED' \| 'DECISION_FAILED' \| 'CANDIDATE_FAILED' \| 'STALE_CANDIDATES' \| 'INVALID_PROMPT' \| 'PREFILL_FAILED'; }> \| Readonly<{ status: 'ready'; }> \| Readonly<{ status: 'unresolved' \| 'blocked' \| 'conflict'; reason: 'DECISION' \| 'FIELD_APPLICABILITY' \| 'EVIDENCE_NOT_APPLICABLE' \| 'NO_FIELDS' \| 'NO_SUBMISSION'; }> \| Readonly<{ status: 'prompt'; clarification: ClarificationElement<E>; }>`
- `ClarificationPreparation#status` · contract property：`"failed" \| "ready" \| "conflict" \| "unresolved" \| "blocked" \| "prompt"`

### ClarificationResponse

- 分类：`type`；声明：`dist/standard-clarification.d.ts`
- 职责：显式用户响应的映射结果。
- 类型声明：`type ClarificationResponse<E extends string> = Readonly<{ status: 'failed'; reason: 'INVALID_RESPONSE'; }> \| Readonly<{ status: 'other'; action: InteractionResponse['action']; }> \| Readonly<{ status: 'values'; action: 'submit' \| 'revise'; values: readonly Readonly<{ key: E; origin: 'user'; value: Value; }>[]; }>`
- `ClarificationResponse#status` · contract property：`"failed" \| "other" \| "values"`

### DecisionCondition

- 分类：`type`；声明：`dist/standard-decision.d.ts`
- 职责：当前领域判断，不将未知或冲突当成否定。
- 类型声明：`type DecisionCondition = 'yes' \| 'no' \| 'unknown' \| 'conflict'`

### DecisionDescription

- 分类：`type`；声明：`dist/standard-decision.d.ts`
- 职责：领域提供的四态决策、依赖和优先级。
- 类型声明：`interface DecisionDescription<K extends string> { readonly key: K; readonly dependsOn: readonly K[]; readonly applicable: DecisionCondition; readonly required: DecisionCondition; readonly satisfied: DecisionCondition; readonly priority: number; }`
- `DecisionDescription#applicable` · contract property readonly：`DecisionCondition`
- `DecisionDescription#dependsOn` · contract property readonly：`readonly K[]`
- `DecisionDescription#key` · contract property readonly：`K`
- `DecisionDescription#priority` · contract property readonly：`number`
- `DecisionDescription#required` · contract property readonly：`DecisionCondition`
- `DecisionDescription#satisfied` · contract property readonly：`DecisionCondition`

### DecisionSelection

- 分类：`type`；声明：`dist/standard-decision.d.ts`
- 职责：必要决策选择及阻塞、未知和冲突。
- 类型声明：`type DecisionSelection<K extends string> = Readonly<{ complete: false; reason: 'LIMIT' \| 'INVALID_DECISION' \| 'INVALID_DEPENDENCY'; }> \| (Readonly<{ complete: true; rows: readonly Row<K>[]; }> & (Readonly<{ status: 'next'; key: K; }> \| Readonly<{ status: 'ready' \| 'unresolved' \| 'blocked' \| 'conflict'; }>))`
- `DecisionSelection#complete` · contract property：`boolean`

### EvidenceContext

- 分类：`type`；声明：`dist/standard-evidence.d.ts`
- 职责：本轮范围、修订及可选时间。
- 类型声明：`interface EvidenceContext { readonly scope: string; readonly revisions: ReadonlyMap<string, string>; readonly asOf?: number; }`
- `EvidenceContext#asOf` · contract property readonly optional：`number`
- `EvidenceContext#revisions` · contract property readonly：`ReadonlyMap<string, string>`
- `EvidenceContext#scope` · contract property readonly：`string`

### EvidenceDependency

- 分类：`type`；声明：`dist/standard-evidence.d.ts`
- 职责：证据依赖关系。
- 类型声明：`interface EvidenceDependency<K extends string> { readonly key: K; readonly dependsOn: readonly K[]; }`
- `EvidenceDependency#dependsOn` · contract property readonly：`readonly K[]`
- `EvidenceDependency#key` · contract property readonly：`K`

### EvidenceInvalidation

- 分类：`type`；声明：`dist/standard-evidence.d.ts`
- 职责：变更导致的失效和保留键集合。
- 类型声明：`type EvidenceInvalidation<K extends string> = Failure \| Readonly<{ complete: true; stale: readonly K[]; retained: readonly K[]; }>`
- `EvidenceInvalidation#complete` · contract property：`boolean`

### EvidenceObservation

- 分类：`type`；声明：`dist/standard-evidence.d.ts`
- 职责：带来源、范围、修订和状态的观察。
- 类型声明：`type EvidenceObservation<K extends string, V> = Readonly<{ key: K; origin: EvidenceOrigin; source: Readonly<{ id: string; scope: string; revision: string; validity?: Readonly<{ from: number; until: number; }>; }>; }> & (Readonly<{ state: 'known'; value: V; }> \| Readonly<{ state: 'unknown' \| 'not-applicable'; }>)`
- `EvidenceObservation#key` · contract property：`K`
- `EvidenceObservation#origin` · contract property：`EvidenceOrigin`
- `EvidenceObservation#source` · contract property：`Readonly<{ id: string; scope: string; revision: string; validity?: Readonly<{ from: number; until: number; }>; }>`
- `EvidenceObservation#state` · contract property：`"unknown" \| "known" \| "not-applicable"`

### EvidenceOrigin

- 分类：`type`；声明：`dist/standard-evidence.d.ts`
- 职责：局部意图证据的来源类别；推荐只作为提案，默认需显式许可。
- 类型声明：`type EvidenceOrigin = 'authority' \| 'user' \| 'derived' \| 'default' \| 'recommendation'`

### EvidenceRequirement

- 分类：`type`；声明：`dist/standard-evidence.d.ts`
- 职责：领域声明的证据键及接受来源。
- 类型声明：`interface EvidenceRequirement<K extends string> { readonly key: K; readonly accepts: readonly Exclude<EvidenceOrigin, 'recommendation'>[]; }`
- `EvidenceRequirement#accepts` · contract property readonly：`readonly ("user" \| "authority" \| "derived" \| "default")[]`
- `EvidenceRequirement#key` · contract property readonly：`K`

### EvidenceResolution

- 分类：`type`；声明：`dist/standard-evidence.d.ts`
- 职责：证据遍历完整性与逐键结论。
- 类型声明：`type EvidenceResolution<K extends string, V> = Failure \| Readonly<{ complete: true; items: readonly (Readonly<{ key: K; evidence: readonly EvidenceObservation<K, V>[]; proposals: readonly EvidenceObservation<K, V>[]; }> & (Readonly<{ status: 'resolved'; value: V; }> \| Readonly<{ status: 'missing'; reason: 'NO_OBSERVATION'; }> \| Readonly<{ status: 'unknown'; reason: 'NO_APPLICABLE_EVIDENCE' \| 'NO_ACCEPTED_ORIGIN' \| 'EXPLICIT_UNKNOWN'; }> \| Readonly<{ status: 'conflict'; reason: 'CONFLICTING_EVIDENCE'; }> \| Readonly<{ status: 'not-applicable'; reason: 'EXPLICIT_NOT_APPLICABLE'; }>))[]; }>`
- `EvidenceResolution#complete` · contract property：`boolean`

### InteractionCandidate

- 分类：`type`；声明：`dist/interaction-protocol.d.ts`
- 职责：语义交互只传输有界 JSON 数据，不解释领域规则或可执行代码。
- 类型声明：`interface InteractionCandidate { readonly id: string; readonly label: string; readonly reason?: string; readonly scope?: string; readonly recommended?: boolean; }`
- `InteractionCandidate#id` · contract property readonly：`string`
- `InteractionCandidate#label` · contract property readonly：`string`
- `InteractionCandidate#reason` · contract property readonly optional：`string`
- `InteractionCandidate#recommended` · contract property readonly optional：`boolean`
- `InteractionCandidate#scope` · contract property readonly optional：`string`

### InteractionDecision

- 分类：`type`；声明：`dist/standard-interaction.d.ts`
- 职责：领域分析的继续澄清或已确定意图。
- 类型声明：`type InteractionDecision<S, I, E extends string = string> = { readonly kind: 'ready'; readonly intent: I; readonly invalidate?: readonly string[]; } \| { readonly kind: 'clarify'; readonly state: S; readonly prompt: InteractionPromptSpec; readonly clarification?: never; readonly invalidate?: readonly string[]; } \| { readonly kind: 'clarify'; readonly state: S; readonly clarification: ClarificationElement<E>; readonly prompt?: never; readonly invalidate?: readonly string[]; }`
- `InteractionDecision#invalidate` · contract property readonly optional：`readonly string[]`
- `InteractionDecision#kind` · contract property readonly：`"ready" \| "clarify"`

### InteractionElement

- 分类：`standard-element`；声明：`dist/standard-interaction.d.ts`
- 职责：一个逻辑意图的运行期交互；领域判断与授权始终由应用负责。
- 获取方式：public constructor / new
- 构造声明：`(options?: { readonly onPrompt?: (prompt: InteractionPrompt, interaction: InteractionElement) => void; } \| undefined): InteractionElement`
- `InteractionElement#cancel` · instance method：`() => void`；调用：`(): void`
- `InteractionElement#current` · instance method：`() => InteractionPrompt \| undefined`；调用：`(): InteractionPrompt \| undefined`
- `InteractionElement#run` · instance method：`<T>(limits: WorkflowLimits, work: (scope: InteractionScope) => Maybe<Outcome<T>>) => Promise<Outcome<T>>`；调用：`<T>(limits: WorkflowLimits, work: (scope: InteractionScope) => Maybe<Outcome<T>>): Promise<Outcome<T>>`
- `InteractionElement#runIn` · instance method：`<T>(root: NativeWorkflowContext, work: (scope: InteractionScope) => Maybe<Outcome<T>>) => Promise<Outcome<T>>`；调用：`<T>(root: NativeWorkflowContext, work: (scope: InteractionScope) => Maybe<Outcome<T>>): Promise<Outcome<T>>`
- `InteractionElement#submit` · instance method：`(input: unknown) => InteractionSubmitResult`；调用：`(input: unknown): InteractionSubmitResult`

### InteractionEvent

- 分类：`type`；声明：`dist/standard-interaction.d.ts`
- 职责：真实分析事件；只有绑定路径交付当前实际用户响应的领域键映射。
- 类型声明：`type InteractionEvent<E extends string = string> = { readonly kind: 'initial'; readonly records: readonly InteractionRecord[]; readonly clarification?: never; } \| { readonly kind: 'response'; readonly response: InteractionResponse; readonly records: readonly InteractionRecord[]; readonly clarification?: never; } \| { readonly kind: 'response'; readonly response: InteractionResponse; readonly records: readonly InteractionRecord[]; readonly clarification: Exclude<ClarificationResponse<E>, { status: 'failed'; }>; }`
- `InteractionEvent#clarification` · contract property readonly optional：`Readonly<{ status: "other"; action: InteractionResponse["action"]; }> \| Readonly<{ status: "values"; action: "submit" \| "revise"; values: readonly Readonly<{ key: E; origin: "user"; value: Value; }>[]; }>`
- `InteractionEvent#kind` · contract property readonly：`"initial" \| "response"`
- `InteractionEvent#records` · contract property readonly：`readonly InteractionRecord[]`

### InteractionField

- 分类：`type`；声明：`dist/interaction-protocol.d.ts`
- 职责：原生语义表单的字段类型与约束。
- 类型声明：`type InteractionField = FieldBase & ({ readonly kind: 'string' \| 'text' \| 'file'; readonly minLength?: number; readonly maxLength?: number; } \| { readonly kind: 'number'; readonly min?: number; readonly max?: number; } \| { readonly kind: 'boolean'; } \| { readonly kind: 'choice' \| 'multi-choice'; readonly options: readonly InteractionCandidate[]; readonly completeness: 'complete' \| 'incomplete'; readonly comparison?: readonly { readonly label: string; readonly cells: Readonly<Record<string, string>>; }[]; })`
- `InteractionField#id` · contract property readonly：`string`
- `InteractionField#kind` · contract property readonly：`"string" \| "number" \| "boolean" \| "text" \| "file" \| "choice" \| "multi-choice"`
- `InteractionField#label` · contract property readonly：`string`
- `InteractionField#prefill` · contract property readonly optional：`{ readonly value: Value; readonly source: string; }`
- `InteractionField#required` · contract property readonly optional：`boolean`

### InteractionPrompt

- 分类：`type`；声明：`dist/interaction-protocol.d.ts`
- 职责：实际发布且带意图身份与修订的表单。
- 类型声明：`interface InteractionPrompt extends InteractionPromptSpec { readonly intentId: string; readonly revision: number; }`
- `InteractionPrompt#actions` · contract property readonly：`readonly Action[]`
- `InteractionPrompt#decisionKey` · contract property readonly：`string`
- `InteractionPrompt#description` · contract property readonly optional：`string`
- `InteractionPrompt#fields` · contract property readonly：`readonly InteractionField[]`
- `InteractionPrompt#intentId` · contract property readonly：`string`
- `InteractionPrompt#revision` · contract property readonly：`number`
- `InteractionPrompt#title` · contract property readonly：`string`

### InteractionPromptSpec

- 分类：`type`；声明：`dist/interaction-protocol.d.ts`
- 职责：由领域组织的待发布表单内容。
- 类型声明：`interface InteractionPromptSpec { readonly decisionKey: string; readonly title: string; readonly description?: string; readonly fields: readonly InteractionField[]; readonly actions: readonly Action[]; }`
- `InteractionPromptSpec#actions` · contract property readonly：`readonly Action[]`
- `InteractionPromptSpec#decisionKey` · contract property readonly：`string`
- `InteractionPromptSpec#description` · contract property readonly optional：`string`
- `InteractionPromptSpec#fields` · contract property readonly：`readonly InteractionField[]`
- `InteractionPromptSpec#title` · contract property readonly：`string`

### InteractionRecord

- 分类：`type`；声明：`dist/interaction-protocol.d.ts`
- 职责：响应与其当前有效性。
- 类型声明：`interface InteractionRecord { readonly response: InteractionResponse; readonly valid: boolean; }`
- `InteractionRecord#response` · contract property readonly：`InteractionResponse`
- `InteractionRecord#valid` · contract property readonly：`boolean`

### InteractionResponse

- 分类：`type`；声明：`dist/interaction-protocol.d.ts`
- 职责：客户端响应动作与显式数据。
- 类型声明：`type InteractionResponse = Readonly<{ intentId: string; revision: number; decisionKey: string; }> & ({ readonly action: 'submit'; readonly values: Values; } \| { readonly action: 'revise'; readonly values: Values; } \| { readonly action: 'revise' \| 'text'; readonly text: string; } \| { readonly action: 'no-fit' \| 'reject' \| 'cancel'; })`
- `InteractionResponse#action` · contract property readonly：`"text" \| "submit" \| "revise" \| "no-fit" \| "reject" \| "cancel"`
- `InteractionResponse#decisionKey` · contract property：`string`
- `InteractionResponse#intentId` · contract property：`string`
- `InteractionResponse#revision` · contract property：`number`

### InteractionScope

- 分类：`type`；声明：`dist/standard-interaction.d.ts`
- 职责：同一交互根中的分析、处理及取消信号。
- 类型声明：`interface InteractionScope { readonly root: NativeWorkflowContext; readonly signal: AbortSignal; resolve<S, I, E extends string = string>(initial: S, decide: (state: Readonly<S>, event: InteractionEvent<E>, root: NativeWorkflowContext, signal: AbortSignal) => Maybe<Outcome<InteractionDecision<S, I, E>>>): Promise<Outcome<I>>; step<T>(action: () => Maybe<Outcome<T>>): Promise<Outcome<T>>; }`
- `InteractionScope#resolve` · contract method：`<S, I, E extends string = string>(initial: S, decide: (state: Readonly<S>, event: InteractionEvent<E>, root: NativeWorkflowContext, signal: AbortSignal) => Maybe<Outcome<InteractionDecision<S, I, E>>>) => Promise<Outcome<I>>`；调用：`<S, I, E extends string = string>(initial: S, decide: (state: Readonly<S>, event: InteractionEvent<E>, root: NativeWorkflowContext, signal: AbortSignal) => Maybe<Outcome<InteractionDecision<S, I, E>>>): Promise<Outcome<I>>`
- `InteractionScope#root` · contract property readonly：`NativeWorkflowContext`
- `InteractionScope#signal` · contract property readonly：`AbortSignal`
- `InteractionScope#step` · contract method：`<T>(action: () => Maybe<Outcome<T>>) => Promise<Outcome<T>>`；调用：`<T>(action: () => Maybe<Outcome<T>>): Promise<Outcome<T>>`

### InteractionSubmitResult

- 分类：`type`；声明：`dist/interaction-protocol.d.ts`
- 职责：响应捕获确认；不是业务成功。
- 类型声明：`type InteractionSubmitResult = { readonly accepted: true; } \| { readonly accepted: false; readonly code: 'NO_PENDING' \| 'STALE_RESPONSE' \| 'WRONG_INTENT' \| 'INVALID_RESPONSE' \| 'ALREADY_SETTLED'; }`
- `InteractionSubmitResult#accepted` · contract property readonly：`boolean`

### invalidateEvidence

- 分类：`function`；声明：`dist/standard-evidence.d.ts`
- 职责：当前意图的显式有限依赖；缺少声明时有变更即保守失效，空列表表示无依赖。
- 调用签名：`<K extends string>(keys: readonly K[], changed: readonly K[], declarations: readonly EvidenceDependency<K>[], limits: Readonly<{ maxItems: number; maxDependencies: number; }>): EvidenceInvalidation<K>`

### prepareCandidates

- 分类：`function`；声明：`dist/standard-candidates.d.ts`
- 职责：组织已取得的领域候选；只把显示投影传给交互协议，业务值留在领域内部。
- 调用签名：`<T>(source: CandidateSource<T>, current: Readonly<{ scope: string; revision: string; }>, policy: Readonly<{ assess: (entry: CandidateEntry<T>) => CandidateAssessment; project: (entry: CandidateEntry<T>) => CandidateProjection; comparisonLabels: readonly string[]; }>, limits: BoundedQueryLimits): CandidatePreparation<T>`

### resolveEvidence

- 分类：`function`；声明：`dist/standard-evidence.d.ts`
- 职责：只组织已取得的证据，不读取数据源。complete 表示遍历完整，不表示全部已确定。
- 调用签名：`<K extends string, V>(requirements: readonly EvidenceRequirement<K>[], observations: readonly EvidenceObservation<K, V>[], context: EvidenceContext, policy: Readonly<{ equal: (key: K, left: V, right: V) => boolean; rank?: (observation: EvidenceObservation<K, V>) => number; }>, maxItems: number): EvidenceResolution<K, V>`

### runInteractiveRecognitionHandling

- 分类：`function`；声明：`dist/standard-interactive-recognition.d.ts`
- 职责：同根识别兼分析、必要澄清、处理；复杂业务仍可直接组合原 InteractionScope。
- 调用签名：`<S, I, O, E extends string = string>(interaction: InteractionElement, limits: WorkflowLimits, initial: S, decide: (state: Readonly<S>, event: InteractionEvent<E>, root: NativeWorkflowContext, signal: AbortSignal) => Maybe<Outcome<InteractionDecision<S, I, E>>>, handle: (intent: I, scope: InteractionScope) => Maybe<Outcome<O>>): Promise<Outcome<O>>`

### selectNextDecision

- 分类：`function`；声明：`dist/standard-decision.d.ts`
- 职责：根据当前证据的领域判断选择必要决策；不执行领域规则、工作流或外部操作。
- 调用签名：`<K extends string>(decisions: readonly DecisionDescription<K>[], limits: Readonly<{ maxItems: number; maxDependencies: number; }>): DecisionSelection<K>`
