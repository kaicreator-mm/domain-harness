"""D01 类型声明（API.tsv 的 46 项 ``type``）：``durable-contract.ts`` 的合同类型与
``durable-codec.ts`` / ``durable-artifact.ts`` 的数据形状。

本模块**不写** ``from __future__ import annotations``（含 ``TypedDict`` / ``NotRequired`` /
``Required`` 的模块加它会让这些标记在运行时变成字符串，``__required_keys__`` 判断出错）。
TS 大量泛型（``DurableReply<T>`` 等）按本仓库惯例收敛为值域类型别名（``JsonValue`` /
``Mapping[str, Any]``）；``DurableValueCodec`` 等带方法的接口用 ``Protocol``。
"""
from typing import Any, Literal, Mapping, NotRequired, Protocol, Required, TypeAlias, TypedDict, runtime_checkable

from domain_harness.base import JsonValue

#: ``WorkflowSlot``（W03 ``domain_harness.region`` 根导出）在合同里按不透明能力值引用。
WorkflowSlotLike: TypeAlias = Any
#: ``WorkflowRegionDefinition``（W03）在合同里按不透明定义值引用。
RegionDefinitionLike: TypeAlias = Any
#: ``NativeWorkflowContext`` / ``WorkflowLimits`` / ``WorkflowControlOptions`` /
#: ``WorkflowCompletionPolicy`` / ``StandardWorkflowOutcome`` 按上游已集成模块的形状引用。
NativeContextLike: TypeAlias = Any


# ---------------------------------------------------------------- durable-contract.ts:18-30

#: ``durable-contract.ts:18-23``。持久操作的脱敏错误码（25 个，封闭集合）。
DurableErrorCode: TypeAlias = Literal[
    "INVALID_DEFINITION", "PIN_MISMATCH", "CODEC_INVALID", "BOUND_EXCEEDED", "SCOPE_DENIED",
    "REVISION_CONFLICT", "OWNER_UNPROVEN", "OWNER_BUSY", "STALE_EPOCH",
    "CONTROL_STOPPED", "WAIT_MISMATCH", "WAIT_EXPIRED", "CONFLICT_ACTIVE", "STORE_UNADMITTED",
    "STORE_CORRUPT", "STORE_IO", "STORE_BUSY", "COMMIT_UNKNOWN", "RESTORE_UNPROVEN",
    "PROVIDER_UNKNOWN", "MODEL_UNKNOWN", "ARTIFACT_STALE", "CLOCK_UNPROVEN", "DEADLINE_EXPIRED",
    "BUDGET_EXHAUSTED",
]


class AcceptedReply(TypedDict):
    """``durable-contract.ts:29`` ``DurableReply<T>`` 的接纳形态。"""

    kind: Literal["accepted"]
    value: JsonValue


class RejectedReply(TypedDict):
    """``durable-contract.ts:30`` ``DurableReply<T>`` 的拒绝/不确定形态。"""

    kind: Literal["rejected", "unknown"]
    code: DurableErrorCode


#: ``durable-contract.ts:29-30``。
DurableReply: TypeAlias = AcceptedReply | RejectedReply


# ---------------------------------------------------------------- durable-contract.ts:36-103

class DefinitionPin(TypedDict):
    """``durable-contract.ts:36-45``：定义、包及 Codec 清单的精确持久身份。"""

    definitionId: str
    version: str
    packageId: str
    packageDigest: str
    schemaVersion: int
    codecId: str
    codecVersion: int
    codecManifestDigest: str


@runtime_checkable
class DurableValueCodec(Protocol):
    """``durable-contract.ts:51-56``：可信业务值的类型化编码与解码。"""

    id: str
    version: int

    def encode(self, value: Any) -> JsonValue: ...

    def decode(self, encoded: JsonValue) -> DurableReply: ...


class DurableStoreLimits(TypedDict, total=True):
    """``durable-contract.ts:62-93``：可配置的客户端存储及运行资源边界（29 个必填整数键）。"""

    maxRecordBytes: int
    maxCheckpointBytes: int
    maxLocalMemoryBytes: int
    maxReturnItems: int
    maxExaminedItems: int
    maxRuns: int
    maxMemoryRecords: int
    maxOccurrencesPerRun: int
    maxWaitsPerRun: int
    maxOperationsPerRun: int
    maxDependencyVertices: int
    maxDependencyEdges: int
    maxDepth: int
    maxJsonItems: int
    maxKeyBytes: int
    maxPayloadBytes: int
    maxPhysicalBytes: int
    busyTimeoutMs: int
    activeSliceMs: int
    maxSafeRetries: int
    localOperationMs: int
    pageOperationMs: int
    maintenanceMs: int
    observationMs: int
    maxObservationsPerOperation: int
    maxStageSubjects: int
    maxManagedFiles: int
    maxRetainedBackups: int
    maxReconcileSubjectsPerCall: int


class EffectiveStorePolicy(TypedDict):
    """``durable-contract.ts:99-103``：当前客户端配置的版本、摘要及完整限额。"""

    revision: int
    digest: str
    limits: DurableStoreLimits


# ---------------------------------------------------------------- durable-contract.ts:267-357

#: ``durable-contract.ts:267-268``。
RunPhase: TypeAlias = Literal[
    "CREATED", "RUNNING", "WAITING", "PAUSED", "RECOVERING", "UNKNOWN",
    "SUCCEEDED", "FAILED", "REJECTED", "CANCELLED", "TIMED_OUT",
]


class RunView(TypedDict):
    """``durable-contract.ts:275-277``：当前授权下返回的持久运行状态投影。"""

    id: str
    rootId: str
    parentId: NotRequired[str]
    pin: DefinitionPin
    phase: RunPhase
    revision: int
    controlRevision: int
    epoch: int
    delivery: Literal["pending", "acknowledged", "unavailable"]
    reason: NotRequired[str]


class DurableResultView(TypedDict):
    """``durable-contract.ts:282``：受信 Run 状态及已验证的持久业务结果；非终态没有业务结果。"""

    run: RunView
    outcome: NotRequired[Any]
    resultRevision: NotRequired[int]


class RunPage(TypedDict):
    """``durable-contract.ts:287``：有界的任务状态页及不透明游标。"""

    records: list[RunView]
    complete: bool
    nextCursor: NotRequired[str]


#: ``durable-contract.ts:292``。
MemoryScopeKind: TypeAlias = Literal["step", "workflow", "task", "session", "user", "app"]


class MemoryScope(TypedDict):
    """``durable-contract.ts:297``：领域授权所使用的明确作用域身份。"""

    kind: MemoryScopeKind
    id: str


class MemoryRef(TypedDict):
    """``durable-contract.ts:302``：记忆的精确领域、编码、作用域、位置及修订引用。"""

    id: str
    revision: int
    scope: MemoryScope
    fieldKey: str
    domainId: str
    domainPin: str
    codecId: str
    codecVersion: int
    location: Mapping[str, Any]


class SourceReference(TypedDict):
    """``durable-contract.ts:307``：受信来源身份、修订及可选有效期。"""

    sourceId: str
    revision: str
    scope: MemoryScope
    validUntil: NotRequired[float]


class ConfirmationView(TypedDict):
    """``durable-contract.ts:312``：领域确认及其来源，不代表永久授权。"""

    status: Literal["confirmed", "observed", "derived", "inferred", "invalidated", "revoked"]
    source: SourceReference
    confirmedAt: NotRequired[float]


class MemoryMetadata(TypedDict):
    """``durable-contract.ts:317``：经授权的记忆元数据，不包含业务值。"""

    ref: MemoryRef
    status: Literal["confirmed", "observed", "derived", "inferred", "invalidated", "revoked"]
    provenance: list[SourceReference]
    confirmations: list[ConfirmationView]
    retentionUntil: float
    validUntil: NotRequired[float]


class MemoryRecord(TypedDict):
    """``durable-contract.ts:322-323``：带精确引用、来源及状态的类型化业务记忆。"""

    ref: MemoryRef
    value: Any
    status: Literal["confirmed", "observed", "derived", "inferred"]
    sources: list[MemoryRef]
    provenance: list[SourceReference]
    validUntil: NotRequired[float]


class MemoryCandidate(TypedDict):
    """``durable-contract.ts:328-329``：尚待领域确认的类型化记忆候选。"""

    value: Any
    origin: Literal["user", "authority", "derived", "inferred"]
    sources: list[MemoryRef]
    provenance: list[SourceReference]
    validUntil: NotRequired[float]


@runtime_checkable
class MemoryField(Protocol):
    """``durable-contract.ts:334-336``：受信字段的编码、作用域、保留期与确认规则。

    ``confirm`` 回调返回 ``DurableReply``；``codec`` 是 :class:`DurableValueCodec`。
    """

    codec: DurableValueCodec
    scopes: list[str]
    maxEntries: int
    retentionMs: int

    def confirm(self, candidate: MemoryCandidate) -> DurableReply: ...


#: ``durable-contract.ts:341`` ``MemoryFields<M>``：领域记忆字段映射（键为 M 的字段名）。
MemoryFields: TypeAlias = Mapping[str, MemoryField]


class MemoryQuery(TypedDict):
    """``durable-contract.ts:346``：有界记忆查询及连接游标。"""

    scope: MemoryScope
    limit: int
    maxExamined: int
    cursor: NotRequired[str]


class MemoryPage(TypedDict):
    """``durable-contract.ts:351-352``：有界查询记录、检查计数及完成状态。"""

    records: list[MemoryRecord]
    examined: int
    complete: bool
    nextCursor: NotRequired[str]


class MemoryDomain(TypedDict):
    """``durable-contract.ts:357``：在受信应用组合阶段注册的记忆领域。"""

    id: str
    pin: str
    fields: MemoryFields


# ---------------------------------------------------------------- durable-contract.ts:359-432

@runtime_checkable
class WorkflowMemoryAccess(Protocol):
    """``durable-contract.ts:359-370``：定义的 ``WorkflowMemoryAccess`` 窄读取协议。

    只建持久协议类型，不建业务注册平台；全部返回 ``DurableReply``。
    """

    def read(self, key: str, ref: MemoryRef) -> DurableReply: ...

    def query(self, key: str, request: MemoryQuery) -> DurableReply: ...

    def capture(self, key: str, scope: MemoryScope, candidate: MemoryCandidate) -> DurableReply: ...

    def correct(self, key: str, ref: MemoryRef, candidate: MemoryCandidate) -> DurableReply: ...

    def metadata(self, ref: MemoryRef) -> DurableReply: ...

    def queryMetadata(self, key: str, request: MemoryQuery) -> DurableReply: ...

    def revoke(self, ref: MemoryRef) -> DurableReply: ...

    def remove(self, ref: MemoryRef) -> DurableReply: ...

    def handoff(self, ref: MemoryRef, target: MemoryScope) -> DurableReply: ...


#: ``durable-contract.ts:376``。
WaitKind: TypeAlias = Literal["user", "approval", "child", "external-job", "time", "dependency", "readback"]


class WaitVerification(TypedDict):
    """``durable-contract.ts:381``：来源验证结果：类型化投影、来源修订与非授权的证据引用。"""

    value: Any
    sourceRevision: str
    evidenceRef: str


@runtime_checkable
class WaitSource(Protocol):
    """``durable-contract.ts:386-387``：登记的等待来源（``verify`` 为异步回调）。"""

    id: str
    pin: str
    codec: DurableValueCodec

    def verify(self, event: "WaitEvent") -> Any: ...


class PendingWaitView(TypedDict):
    """``durable-contract.ts:392-393``：当前授权下的等待视图。"""

    runId: str
    waitId: str
    spec: "WaitSpec"
    expectedRevision: int
    publicationRevision: int
    expectedControlRevision: int
    phase: Literal["pending", "consumed"]
    publication: Literal["pending", "acknowledged"]


class DueWaitView(TypedDict):
    """``durable-contract.ts:398``：到期等待的受信投影。"""

    runId: str
    waitId: str
    dueAt: float
    expectedRevision: int
    expectedControlRevision: int


class DueWaitPage(TypedDict):
    """``durable-contract.ts:403``：有界的到期等待页及不透明游标。"""

    records: list[DueWaitView]
    complete: bool
    nextCursor: NotRequired[str]


class WaitSpec(TypedDict):
    """``durable-contract.ts:408-409``：等待规格。"""

    kind: WaitKind
    sourceId: str
    correlation: str
    decisionKey: str
    expiresAt: NotRequired[float]
    dueAt: NotRequired[float]
    inputCodecId: str
    prompt: JsonValue


class WaitEvent(TypedDict):
    """``durable-contract.ts:414-415``：Host 提交的输入投影。"""

    waitId: str
    eventId: str
    expectedRevision: int
    correlation: str
    sourceId: str
    decisionKey: str
    expectedControlRevision: int
    payload: JsonValue


class AcceptedWaitInput(TypedDict):
    """``durable-contract.ts:427``：由持久已接受事件重水化的类型化值。"""

    eventId: str
    waitId: str
    sourceId: str
    value: Any


class PersistentChild(TypedDict):
    """``durable-contract.ts:428``（内部接缝，bind/lookups 用）。"""

    key: str
    pin: DefinitionPin
    input: DurableValueCodec
    output: DurableValueCodec


class PersistentSlot(TypedDict):
    """``durable-contract.ts:429``（内部接缝）。"""

    key: str
    slot: WorkflowSlotLike
    codec: DurableValueCodec


class PersistentActor(TypedDict):
    """``durable-contract.ts:430-431``（内部接缝）。"""

    key: str
    pin: DefinitionPin
    input: DurableValueCodec
    output: DurableValueCodec
    stages: list[str]
    validateStage: Any
    runStage: Any


class PersistentRegion(TypedDict):
    """``durable-contract.ts:432``（内部接缝）。"""

    key: str
    pin: DefinitionPin
    input: DurableValueCodec
    output: DurableValueCodec
    definition: RegionDefinitionLike


# ---------------------------------------------------------------- durable-contract.ts:438-479

@runtime_checkable
class DurableDeclarationRegistry(Protocol):
    """``durable-contract.ts:438-446``：受信定义的有限声明注册器（declare 回调的实参）。"""

    def child(self, slot: PersistentChild, definition: Any) -> None: ...

    def actor(self, actor: PersistentActor) -> None: ...

    def region(self, region: PersistentRegion) -> None: ...

    def slot(self, slot: PersistentSlot) -> None: ...

    def wait(self, source: WaitSource) -> None: ...

    def memory(self, domain: MemoryDomain) -> None: ...

    def operation(self, adapter: "OperationAdapter") -> None: ...


class DurableWorkflowDefinition(TypedDict, total=False):
    """``durable-contract.ts:459-469``：可信持久 Workflow 的类型化定义与声明合同。

    ``durableLimits`` / ``operationRecovery`` 可选；其余键必填。
    """

    pin: Required[DefinitionPin]
    input: Required[DurableValueCodec]
    state: Required[DurableValueCodec]
    output: Required[DurableValueCodec]
    memory: Required[MemoryFields]
    manifest: Required[Any]
    limits: Required[Any]
    durableLimits: NotRequired[Mapping[str, int]]
    control: Required[Any]
    completion: Required[Any]
    initialize: Required[Any]
    continuations: Required[Mapping[str, Any]]
    operationRecovery: NotRequired[Mapping[str, Mapping[str, str]]]


#: ``durable-contract.ts:474``。
ControlAction: TypeAlias = Literal["pause", "resume", "cancel"]


class AccessRequest(TypedDict):
    """``durable-contract.ts:479``：由应用授权策略检查的作用域和操作。"""

    action: Literal[
        "create", "read", "memory-read", "memory-write", "advance", "dispatch",
        "control", "restore", "settle", "configure-limits",
    ]
    scope: MemoryScope
    runId: NotRequired[str]


# ---------------------------------------------------------------- durable-contract.ts:484-554

class OwnerIncarnation(TypedDict):
    """``durable-contract.ts:484``：实际 Host 进程的受信 incarnation 身份。"""

    id: str
    hostId: str
    processId: int
    incarnationNonce: str


class KnownStoreIdentity(TypedDict):
    """``durable-contract.ts:495-496``：外部可信连续性校验所使用的精确存储身份。"""

    storeId: str
    namespace: str
    path: str
    generation: int
    manifestDigest: str
    policyRevision: int
    policyDigest: str


class TrustedTime(TypedDict):
    """``durable-contract.ts:501``：受信时钟读数及其来源。"""

    wallMs: float
    sourceId: str


@runtime_checkable
class TrustedHostPolicy(Protocol):
    """``durable-contract.ts:506-512``：应用当前授权、时钟、连续性及所有权的可信边界。"""

    def currentOwner(self) -> OwnerIncarnation: ...

    def confirmContinuity(self, identity: KnownStoreIdentity) -> DurableReply: ...

    def trustedNow(self) -> DurableReply: ...

    def verifyCurrentness(self, subject: Any) -> Any: ...

    def authorize(self, request: AccessRequest) -> DurableReply: ...

    def confirmExclusiveMaintenance(self, identity: KnownStoreIdentity) -> DurableReply: ...

    def confirmFormerStopped(self, previous: OwnerIncarnation) -> DurableReply: ...


class StoreOptions(TypedDict):
    """``durable-contract.ts:518-519``：可信 Host 提供的客户端存储启动选项。"""

    path: str
    namespace: str
    storeId: str
    policy: TrustedHostPolicy
    limits: NotRequired[Mapping[str, int]]
    declarations: Any


class ArtifactReference(TypedDict):
    """``durable-contract.ts:525-526``：类型化外部资源引用，不是资源本身或可转授的权限。"""

    id: str
    owner: MemoryScope
    runId: str
    occurrenceId: str
    resourceKind: str
    version: str
    digest: NotRequired[str]


class OperationRef(TypedDict):
    """``durable-contract.ts:531``：跨 incarnation 保持同一逻辑操作身份与资源冲突键。"""

    operationId: str
    providerId: str
    resourceNamespace: str
    inputDigest: str
    resourceKey: str
    operationSlot: str


class OperationObservationCommitted(TypedDict):
    """``durable-contract.ts:537`` ``OperationObservation`` 的已证明形态。"""

    kind: Literal["committed", "authoritative-no-effect", "definitively-never-committed"]
    operationId: str
    receiptRef: str


class OperationObservationUnknown(TypedDict):
    """``durable-contract.ts:538`` ``OperationObservation`` 的不确定形态。"""

    kind: Literal["unknown"]
    operationId: str
    code: DurableErrorCode


#: ``durable-contract.ts:536-538``。
OperationObservation: TypeAlias = OperationObservationCommitted | OperationObservationUnknown


class OperationReadback(TypedDict):
    """``durable-contract.ts:543``：受信 Adapter 使用的原始身份与类型化描述符。"""

    original: OperationRef
    descriptor: Any


@runtime_checkable
class OperationAdapter(Protocol):
    """``durable-contract.ts:548-554``：可信注册的外部操作、原始读回和分类合同。"""

    providerId: str
    adapterId: str
    adapterPin: str
    input: DurableValueCodec
    descriptor: DurableValueCodec
    output: DurableValueCodec
    replay: Literal["never", "verified-not-committed-same-id"]

    def resourceNamespace(self, input: Any) -> str: ...

    def makeReadback(self, ref: OperationRef, input: Any) -> Any: ...

    def resourceKey(self, input: Any) -> str: ...

    def dispatch(self, ref: OperationRef, input: Any, signal: Any) -> Any: ...

    def readback(self, original: OperationReadback, signal: Any) -> Any: ...

    def classify(self, original: OperationReadback, outcome: Any) -> DurableReply: ...


__all__ = [
    "AcceptedReply",
    "AcceptedWaitInput",
    "AccessRequest",
    "ArtifactReference",
    "ConfirmationView",
    "ControlAction",
    "DefinitionPin",
    "DueWaitPage",
    "DueWaitView",
    "DurableDeclarationRegistry",
    "DurableErrorCode",
    "DurableReply",
    "DurableResultView",
    "DurableStoreLimits",
    "DurableValueCodec",
    "DurableWorkflowDefinition",
    "EffectiveStorePolicy",
    "KnownStoreIdentity",
    "MemoryCandidate",
    "MemoryDomain",
    "MemoryField",
    "MemoryFields",
    "MemoryMetadata",
    "MemoryPage",
    "MemoryQuery",
    "MemoryRecord",
    "MemoryRef",
    "MemoryScope",
    "MemoryScopeKind",
    "OperationAdapter",
    "OperationObservation",
    "OperationObservationCommitted",
    "OperationObservationUnknown",
    "OperationReadback",
    "OperationRef",
    "OwnerIncarnation",
    "PendingWaitView",
    "RejectedReply",
    "RunPage",
    "RunPhase",
    "RunView",
    "SourceReference",
    "StoreOptions",
    "TrustedHostPolicy",
    "TrustedTime",
    "WaitEvent",
    "WaitKind",
    "WaitSource",
    "WaitSpec",
    "WaitVerification",
    "WorkflowMemoryAccess",
]
