"""DomainHarness Python 持久合同与绑定模块（D01 · Issue #1975）。

移植固定 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的：

- ``packages/domain-harness/src/durable-contract.ts``（限额与策略、定义 pin、结果通道、
  ``DurableErrorCode`` 全集与合同类型；文件尾部的 SQLite 连接接线属 D03 机制，已由 B05 放在
  ``domain_harness.database``，本模块不重复实现）
- ``packages/domain-harness/src/durable-codec.ts``（规范化 JSON、编解码、确定性摘要、
  ``DurableRebindManifest``、定义摘要与 ``bindDurableDefinition``）
- ``packages/domain-harness/src/durable-artifact.ts``（工件引用身份与 ``validate_artifact_reference``）

共 49 项 API.tsv（``task == "D01"``）声明：运行值 3 / 类型 46，``__all__`` 恰为其集合。
根包 ``domain_harness`` 的公共汇总导出属于 G01，本包只通过 ``domain_harness.codec`` 导出，
不修改根 ``__init__.py``。

结果通道：``accepted(value)`` / ``rejected(code)`` 返回普通对象 ``{kind, value}`` /
``{kind, code}``，拒绝不抛异常；受信声明非法抛普通 ``Error('DH_DURABLE_INVALID_DEFINITION')``
（Python 侧 ``name='Error'`` 的异常）。``DurableErrorCode`` 全集 25 个码都是合同数据；D01
表面真正产生的是 INVALID_DEFINITION / PIN_MISMATCH / CODEC_INVALID / BOUND_EXCEEDED /
STORE_CORRUPT / ARTIFACT_STALE / CONTROL_STOPPED，其余 18 码只能作为 ``rejected(code)``
的运行值钉住（产生路径属 D02/D03/D04），本模块不伪造产生路径。

非根导出的内部接缝（供 D02/D03/D04 按「依赖指向已完成前置」的方向导入，以包属性可导入、
不进 ``__all__``）：

- ``resolve_durable_limits`` / ``intersect_durable_limits`` / ``canonical_policy`` /
  ``policy_digest`` / ``decode_policy`` / ``snapshot_definition_pin`` / ``definition_pin_digest`` /
  ``accepted`` / ``rejected`` / ``DURABLE_ERROR_CODES`` / ``LIMIT_KEYS`` / ``PIN_KEYS``
  （``_contract``）
- ``canonical_durable_json`` / ``encode_durable_value`` / ``decode_durable_value`` /
  ``durable_digest`` / ``inspect_rebind_manifest`` / ``memory_only_manifest`` /
  ``registered_memory_domain`` / ``lookup_registered_memory_domain`` /
  ``lookup_operation_adapter`` / ``registered_operation_adapter`` / ``registered_wait_source`` /
  ``lookup_wait_source`` / ``lookup_persistent_slot`` / ``lookup_slot_by_token`` /
  ``lookup_occurrence_declaration`` / ``definition_manifest_digest`` / ``describe_definition`` /
  ``bind_durable_definition``（``_codec``）
- ``artifact_identity`` / ``attach_durable_artifacts``（``_artifact``；``artifactIdentity`` 与
  ``WorkflowMemoryAccess`` 都是模块内合同件，不是 API.tsv 根声明）
- 伴生类型（``_types``）：``AcceptedReply`` / ``RejectedReply`` / ``WorkflowMemoryAccess`` /
  ``PersistentChild`` / ``PersistentSlot`` / ``PersistentActor`` / ``PersistentRegion`` /
  ``OperationObservationCommitted`` / ``OperationObservationUnknown``
"""
from domain_harness.codec._artifact import artifact_identity, attach_durable_artifacts, validate_artifact_reference
from domain_harness.codec._codec import DurableRebindManifest
from domain_harness.codec._codec import (
    bind_durable_definition,
    canonical_durable_json,
    decode_durable_value,
    definition_manifest_digest,
    describe_definition,
    durable_digest,
    encode_durable_value,
    inspect_rebind_manifest,
    lookup_occurrence_declaration,
    lookup_operation_adapter,
    lookup_persistent_slot,
    lookup_registered_memory_domain,
    lookup_slot_by_token,
    lookup_wait_source,
    memory_only_manifest,
    registered_memory_domain,
    registered_operation_adapter,
    registered_wait_source,
)
from domain_harness.codec._contract import (
    DURABLE_ERROR_CODES,
    LIMIT_KEYS,
    PIN_KEYS,
    accepted,
    canonical_policy,
    decode_policy,
    default_durable_store_limits,
    definition_pin_digest,
    intersect_durable_limits,
    policy_digest,
    rejected,
    resolve_durable_limits,
    snapshot_definition_pin,
)
from domain_harness.codec._types import (
    AcceptedReply,
    OperationObservationCommitted,
    OperationObservationUnknown,
    PersistentActor,
    PersistentChild,
    PersistentRegion,
    PersistentSlot,
    RejectedReply,
    WorkflowMemoryAccess,
)
from domain_harness.codec._types import (
    AcceptedWaitInput,
    AccessRequest,
    ArtifactReference,
    ConfirmationView,
    ControlAction,
    DefinitionPin,
    DueWaitPage,
    DueWaitView,
    DurableDeclarationRegistry,
    DurableErrorCode,
    DurableReply,
    DurableResultView,
    DurableStoreLimits,
    DurableValueCodec,
    DurableWorkflowDefinition,
    EffectiveStorePolicy,
    KnownStoreIdentity,
    MemoryCandidate,
    MemoryDomain,
    MemoryField,
    MemoryFields,
    MemoryMetadata,
    MemoryPage,
    MemoryQuery,
    MemoryRecord,
    MemoryRef,
    MemoryScope,
    MemoryScopeKind,
    OperationAdapter,
    OperationObservation,
    OperationReadback,
    OperationRef,
    OwnerIncarnation,
    PendingWaitView,
    RunPage,
    RunPhase,
    RunView,
    SourceReference,
    StoreOptions,
    TrustedHostPolicy,
    TrustedTime,
    WaitEvent,
    WaitKind,
    WaitSource,
    WaitSpec,
    WaitVerification,
    WorkflowMemoryAccess,
)

__all__ = [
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
    "DurableRebindManifest",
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
    "OperationReadback",
    "OperationRef",
    "OwnerIncarnation",
    "PendingWaitView",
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
    "default_durable_store_limits",
    "validate_artifact_reference",
]
