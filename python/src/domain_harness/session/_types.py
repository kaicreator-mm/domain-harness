"""会话与预算的合同类型（移植 workflow-managed-contract.ts 与组合层根导出类型）。

全部为类型声明，字段名保持 TS 原样（``goal`` / ``stage`` / ``asOf`` / ``maxItems`` 等）。
工作流六态结果类型复用 ``domain_harness.actor._outcome``（TS ``StandardWorkflowOutcome``），
证据类型复用 ``domain_harness.decision``（TS ``standard-evidence.ts``）。

含 ``NotRequired`` 的模块不使用 ``from __future__ import annotations``（避免运行期字符串化）。
"""
from typing import Any, Callable, Literal, NotRequired, Protocol, Required, TypedDict, TypeAlias, Union

from domain_harness.actor._outcome import StandardWorkflowOutcome, WorkflowReason
from domain_harness.decision import (
    EvidenceContext,
    EvidenceObservation,
    EvidenceRequirement,
    EvidenceResolution,
)

#: 六态状态字面量。
WorkflowStatus = Literal["COMPLETE", "REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"]
#: 观察记录的阶段等自由文本字段。
StageText = str


class WorkflowControlLimits(TypedDict, total=False):
    """统一根任务的有限资源合同（workflow-managed-contract.ts:13-19）。"""

    maxWork: Required[int]
    maxActiveMs: Required[int]
    maxWallMs: int
    maxSettlementMs: Required[int]
    maxNoProgress: Required[int]
    maxEvents: Required[int]
    maxActiveScopes: Required[int]
    model: NotRequired[dict]


class WorkflowControlOptions(TypedDict, total=False):
    """根任务的可信事实策略、取消与同步观察（workflow-managed-contract.ts:25-32）。"""

    limits: Required[WorkflowControlLimits]
    signal: NotRequired[Any]
    knowledge: Required["WorkflowKnowledgePolicy"]
    current: Required[Callable[[], bool]]
    executionFlow: NotRequired[dict]
    observe: NotRequired[Callable[[Any], None]]
    evidence: NotRequired[dict]


class WorkflowOccurrence(TypedDict, total=False):
    """SDK 分配的作用域、定义、实例和执行尝试标识（workflow-managed-contract.ts:38-42）。"""

    runId: Required[str]
    scopeId: Required[str]
    parentScopeId: str
    definitionId: Required[str]
    instanceId: Required[str]
    attempt: int


class WorkflowKnowledgeFrame(TypedDict):
    """当前可信证据范围与单调事实版本（workflow-managed-contract.ts:48-50）。"""

    epoch: int
    context: EvidenceContext


class WorkflowKnowledgePolicy(TypedDict, total=False):
    """域提供事实读取与比较策略，SDK 只执行有限验证（workflow-managed-contract.ts:56-61）。"""

    current: Required[Callable[[], WorkflowKnowledgeFrame]]
    equal: Required[Callable[[str, Any, Any], bool]]
    rank: NotRequired[Callable[[EvidenceObservation[str, Any]], float]]
    maxItems: Required[int]


class WorkflowTerminalContext(TypedDict, total=False):
    """已预留的只读终止观察窗口（workflow-managed-contract.ts:95-98）。"""

    signal: NotRequired[Any]
    read: NotRequired[Callable[[Any], Any]]


class ModelUsage(TypedDict, total=False):
    """模型使用量保留已观察、估计和未知的区别（workflow-managed-contract.ts:104-107）。"""

    input: Required[int | None]
    output: Required[int | None]
    total: Required[int | None]
    kind: Required[Literal["observed", "estimated", "unavailable"]]


class WorkflowContextView(TypedDict, total=False):
    """当前作用域的有限语义投影（workflow-managed-contract.ts:79-89）。"""

    runId: Required[str]
    scopeId: Required[str]
    goal: Required[str]
    stage: Required[str]
    factRevision: Required[int]
    planRevision: int
    knowledge: NotRequired[Union[EvidenceResolution[str, Any], dict, None]]
    capabilities: Required[list[str]]
    constraints: Required[list[str]]
    progress: Required[list[dict]]
    feedbackRevision: Required[int]
    remaining: Required[dict]


class ExecutionFlowRecord(TypedDict, total=False):
    """执行流结构记录，不包含原始业务值（workflow-managed-contract.ts:143-155）。"""

    runId: Required[str]
    scopeId: Required[str]
    seq: Required[int]
    factRevision: Required[int]
    parentScopeId: str
    planRevision: int
    kind: Required[Literal["scope", "node", "region", "model", "actor", "evidence", "decision"]]
    phase: Required[str]
    metadata: NotRequired[Any]


class ExecutionFlowSnapshot(TypedDict):
    """可选记录的完整性，不代表业务成功（workflow-managed-contract.ts:160-163）。"""

    status: Literal["disabled", "incomplete", "complete"]
    records: list[ExecutionFlowRecord]


class WorkflowNodeOptions(TypedDict, total=False):
    """受控节点绑定的局部知识和当前性策略（workflow-managed-contract.ts:169-173）。"""

    knowledge: Required[WorkflowKnowledgePolicy]
    planRevision: int
    current: Required[Callable[[], bool]]


#: 实际调用结算事实与候选业务结果分离（workflow-managed-contract.ts:179-181）。
WorkflowAttempt: TypeAlias = Union[
    "WorkflowAttemptReturned",
    "WorkflowAttemptSettled",
]


class WorkflowAttemptReturned(TypedDict):
    kind: Literal["returned"]
    outcome: StandardWorkflowOutcome[Any]


class WorkflowAttemptSettled(TypedDict):
    kind: Literal["exception", "cancelled", "timeout", "unsettled"]
    code: str


class WorkflowNode(Protocol):
    """固定、动态及复合 Workflow 共用的原生类型化节点合同（workflow-managed-contract.ts:187-203）。"""

    id: str
    goal: str
    requiredKnowledge: list[EvidenceRequirement[str]]

    knowledge: NotRequired[Callable[[Any, Any], Any]]
    before: Callable[[Any, Any, WorkflowContextView], Any]
    run: Callable[[Any, Any, WorkflowContextView], Any]
    terminalReads: NotRequired[int]
    after: Callable[[Any, WorkflowAttemptReturned | WorkflowAttemptSettled, WorkflowTerminalContext], Any]
    cleanup: NotRequired[Callable[[Any, WorkflowAttemptReturned | WorkflowAttemptSettled], Any]]
    project: Callable[[WorkflowAttemptReturned | WorkflowAttemptSettled], dict]
    replay: NotRequired[Literal["pure-read-only", "never"]]
    context: NotRequired[Callable[[Any], dict]]


class WorkflowActorOptions(TypedDict):
    """XState 实际快照的同步有限语义投影（workflow-managed-contract.ts:209-212）。"""

    project: Callable[[Any], Any]
    maxProjections: int


class WorkflowRoutes(TypedDict):
    """显式声明全部结果分支的六键映射（native-workflow-composition.ts:45-47）。"""

    COMPLETE: Callable[[StandardWorkflowOutcome[Any]], Any]
    REJECT: Callable[[StandardWorkflowOutcome[Any]], Any]
    ASK: Callable[[StandardWorkflowOutcome[Any]], Any]
    WAIT: Callable[[StandardWorkflowOutcome[Any]], Any]
    UNKNOWN: Callable[[StandardWorkflowOutcome[Any]], Any]
    FAILED: Callable[[StandardWorkflowOutcome[Any]], Any]


class WorkflowLimits(TypedDict):
    """同一根 Workflow 的共享调用和步骤额度（native-workflow-composition.ts:17-21）。"""

    maxCalls: int
    maxSteps: int
    maxDepth: int


class WorkflowCompletionPolicy(TypedDict, total=False):
    """受控根任务在真实本地操作结算后验证当前业务目标（workflow-managed-contract.ts:67-73）。"""

    goal: Required[str]
    requiredKnowledge: Required[list[EvidenceRequirement[str]]]
    terminalReads: Required[int]
    observe: NotRequired[Callable[[Any, WorkflowTerminalContext], Any]]
    validate: Required[Callable[[Any, WorkflowContextView], StandardWorkflowOutcome[Any]]]


#: TS ``WorkflowObservation``（workflow-managed-contract.ts:113-137）是按 ``kind`` 区分的判别
#: 联合（scope/node/region/actor/model/evidence）。Python 以 ``total=False`` 字段平铺的 ``dict``
#: 表达：公共字段 ``runId, scopeId, parentScopeId?, seq, factRevision, planRevision?, stage``，
#: 变体字段（``phase`` / ``occurrence`` / ``acceptance`` / ``delivery`` / ``outcome`` / ``usage`` 等）
#: 按变体出现；可选字段缺失时不带键。
WorkflowObservation: TypeAlias = dict

__all__ = [
    "ExecutionFlowRecord",
    "ExecutionFlowSnapshot",
    "ModelUsage",
    "StageText",
    "WorkflowActorOptions",
    "WorkflowAttempt",
    "WorkflowAttemptReturned",
    "WorkflowAttemptSettled",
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
    "WorkflowReason",
    "WorkflowRoutes",
    "WorkflowStatus",
    "WorkflowTerminalContext",
]
