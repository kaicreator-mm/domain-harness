"""DomainHarness 会话与预算模块（W02）。

对应 API.tsv W02 的 22 项声明：运行值 4（``NativeWorkflowContext``、
``StandardWorkflowSession``、``route_workflow_outcome``、``run_recognition_handling``），
类型 18。资源原语（账本/票据/时钟）、ManagedRuntime 与节点执行为内部接缝，仅通过
``domain_harness.session`` 的私有子模块提供，不写入 ``domain_harness`` 顶层包根导出。
"""
from ._composition import (
    NativeWorkflowContext,
    StandardWorkflowSession,
    route_workflow_outcome,
    run_recognition_handling,
)
from ._types import (
    ExecutionFlowRecord,
    ExecutionFlowSnapshot,
    ModelUsage,
    WorkflowActorOptions,
    WorkflowAttempt,
    WorkflowCompletionPolicy,
    WorkflowContextView,
    WorkflowControlLimits,
    WorkflowControlOptions,
    WorkflowKnowledgeFrame,
    WorkflowKnowledgePolicy,
    WorkflowLimits,
    WorkflowNode,
    WorkflowNodeOptions,
    WorkflowObservation,
    WorkflowOccurrence,
    WorkflowRoutes,
    WorkflowTerminalContext,
)

__all__ = [
    "ExecutionFlowRecord",
    "ExecutionFlowSnapshot",
    "ModelUsage",
    "NativeWorkflowContext",
    "StandardWorkflowSession",
    "WorkflowActorOptions",
    "WorkflowAttempt",
    "WorkflowCompletionPolicy",
    "WorkflowContextView",
    "WorkflowControlLimits",
    "WorkflowControlOptions",
    "WorkflowKnowledgeFrame",
    "WorkflowKnowledgePolicy",
    "WorkflowLimits",
    "WorkflowNode",
    "WorkflowNodeOptions",
    "WorkflowObservation",
    "WorkflowOccurrence",
    "WorkflowRoutes",
    "WorkflowTerminalContext",
    "route_workflow_outcome",
    "run_recognition_handling",
]
