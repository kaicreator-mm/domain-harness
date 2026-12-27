"""DomainHarness 标准终态与原生 Actor 模块（W01）。

根导出（对应 API.tsv W01）：``StandardWorkflowOutcome``、``WorkflowElement``、``XStateWorkflowElement``。
其余协议、最小状态表执行器与取消原语为本模块原生接缝（不写入 ``domain_harness`` 顶层包根导出）。
"""
from __future__ import annotations

from ._machine import (
    ActionInfo,
    NativeActor,
    StateMachine,
    assign,
    create_actor,
    create_machine,
    raise_event,
)
from ._outcome import (
    NonCompleteStatus,
    StandardWorkflowOutcome,
    WORKFLOW_EXECUTION_FAILED,
    WORKFLOW_STOPPED,
    WorkflowComplete,
    WorkflowNonComplete,
    WorkflowReason,
    WorkflowStatus,
)
from ._protocol import (
    AbortController,
    AbortSignal,
    Actor,
    ActorLogic,
    ActorScope,
    AttachedActorScope,
    CancellationSignal,
    Observer,
    RootWorkflowScope,
    Snapshot,
    SnapshotStatus,
    Subscription,
    WorkflowActorOptions,
)
from ._workflow import WorkflowElement, XStateWorkflowElement

__all__ = [
    "AbortController",
    "AbortSignal",
    "ActionInfo",
    "Actor",
    "ActorLogic",
    "ActorScope",
    "AttachedActorScope",
    "CancellationSignal",
    "NativeActor",
    "NonCompleteStatus",
    "Observer",
    "RootWorkflowScope",
    "Snapshot",
    "SnapshotStatus",
    "StandardWorkflowOutcome",
    "StateMachine",
    "Subscription",
    "WORKFLOW_EXECUTION_FAILED",
    "WORKFLOW_STOPPED",
    "WorkflowActorOptions",
    "WorkflowComplete",
    "WorkflowElement",
    "WorkflowNonComplete",
    "WorkflowReason",
    "WorkflowStatus",
    "XStateWorkflowElement",
    "assign",
    "create_actor",
    "create_machine",
    "raise_event",
]
