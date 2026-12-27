"""槽位与动态区域的合同类型（TS ``workflow-region-contract.ts`` + ``workflow-slots.ts`` 类型）。

12 项 API.tsv 类型声明（``task == "W03"``）；运行值即 ``_Frozen`` 冻结 dict（见 ``_common``）。
字段名保持 TS 原样。含 ``TypedDict`` 的模块不写 ``from __future__ import annotations``
（避免运行期字符串化破坏 ``__required_keys__``）。
"""
from typing import Any, Callable, List, Literal, NotRequired, Protocol, Required, TypedDict, TypeAlias, Union

from domain_harness.decision import EvidenceDependency, EvidenceObservation, EvidenceRequirement, EvidenceResolution
from domain_harness.session._types import (
    WorkflowContextView,
    WorkflowKnowledgePolicy,
    WorkflowNode,
)

#: 工作流六态结果（TS ``StandardWorkflowOutcome``）。
Outcome: TypeAlias = dict


class _LiteralBinding(TypedDict):
    kind: Required[Literal["literal"]]
    value: Required[Any]


class _ContextBinding(TypedDict):
    kind: Required[Literal["context"]]
    slot: Required[str]


class _ResultBinding(TypedDict):
    kind: Required[Literal["result"]]
    node: Required[str]
    slot: Required[str]


#: 具名输入的有限提案引用（``workflow-region-contract.ts:14-17``）。
WorkflowSlotBinding: TypeAlias = Union[_LiteralBinding, _ContextBinding, _ResultBinding]


class WorkflowNodeProposal(TypedDict, total=False):
    """运行期节点提案（``workflow-region-contract.ts:23-27``）。"""

    alias: Required[str]
    capability: Required[str]
    input: Required[dict]
    initial: NotRequired[list]


class _InsertEdit(TypedDict, total=False):
    kind: Required[Literal["insert"]]
    gap: Required[str]
    before: NotRequired[str]
    node: Required[WorkflowNodeProposal]


class _ReuseEdit(TypedDict, total=False):
    kind: Required[Literal["reuse"]]
    gap: Required[str]
    before: NotRequired[str]
    template: Required[str]
    alias: Required[str]


class _SkipEdit(TypedDict):
    kind: Required[Literal["skip", "remove"]]
    node: Required[str]


class _MoveEdit(TypedDict, total=False):
    kind: Required[Literal["move"]]
    node: Required[str]
    before: NotRequired[str]


class _RebindEdit(TypedDict):
    kind: Required[Literal["rebind"]]
    node: Required[str]
    input: Required[str]
    to: Required[WorkflowSlotBinding]


#: 有限区域编辑候选（``workflow-region-contract.ts:33-38``）。
WorkflowEdit: TypeAlias = Union[_InsertEdit, _ReuseEdit, _SkipEdit, _MoveEdit, _RebindEdit]


class WorkflowRegionProposal(TypedDict):
    """与实际运行、区域及事实版本关联的编辑批次（``workflow-region-contract.ts:44-47``）。"""

    runId: str
    regionId: str
    planRevision: int
    factRevision: int
    edits: list
    action: Literal["continue", "finish", "clarify", "stop"]


class WorkflowRegionLimits(TypedDict):
    """单区域在祖先与根约束内的有限结构和扫描上限（``workflow-region-contract.ts:53-57``）。"""

    maxWork: int
    maxDescendantDepth: int
    maxCandidateBytes: int
    maxJsonDepth: int
    maxJsonItems: int
    maxNodes: int
    maxBindings: int
    maxEdits: int
    maxProjectionBytes: int


class _PlanResultNative(TypedDict, total=False):
    source: Required[Literal["native"]]
    decisionSeq: NotRequired[int]
    proposal: Required[WorkflowRegionProposal]


class _ModelAccess(TypedDict):
    capabilities: list
    contextSlots: list
    resultSlots: list


class _PlanResultModel(TypedDict, total=False):
    source: Required[Literal["model"]]
    decisionSeq: NotRequired[int]
    proposal: Required[WorkflowRegionProposal]
    access: Required[_ModelAccess]


#: 区域视图（``workflow-region-contract.ts:63-68``，扩展 ``WorkflowContextView``）。
class WorkflowRegionView(WorkflowContextView, total=False):
    regionId: Required[str]
    slots: Required[list]
    results: Required[list]
    reader: Required[Any]


class WorkflowFunctionBinding(TypedDict, total=False):
    """原生领域 Function 的输入装配、受控节点及输出编码（``workflow-region-contract.ts:74-82``）。"""

    id: Required[str]
    description: Required[str]
    inputs: Required[dict]
    outputs: Required[dict]
    input: Required[Callable[[Any], Outcome]]
    node: Required[WorkflowNode]
    output: Required[Callable[[Any, Any], Outcome]]
    model: NotRequired[dict]


class WorkflowCapability(TypedDict):
    """工厂分配的能力身份（``workflow-region-contract.ts:88``）。"""

    id: str
    kind: Literal["function", "region"]


class _RefreshResult(TypedDict):
    changed: list
    dependencies: list
    observations: list
    slotEvidence: dict


class WorkflowRegionDefinition(TypedDict, total=False):
    """区域声明合同（``workflow-region-contract.ts:94-124``）。"""

    id: Required[str]
    goal: Required[str]
    constraints: Required[list]
    limits: Required[WorkflowRegionLimits]
    capabilities: Required[list]
    knowledge: Required[WorkflowKnowledgePolicy]
    current: Required[Callable[[], bool]]
    requiredKnowledge: Required[List[EvidenceRequirement[str]]]
    optionalKnowledge: Required[List[EvidenceRequirement[str]]]
    contextSlots: Required[dict]
    layout: Required[list]
    #: refresh 返回 ``{changed, dependencies, observations, slotEvidence}``（六态 Outcome 包装）。
    refresh: Required[Callable[[Any, Any, Any, Any], Any]]
    plan: Required[Callable[[Any, Any], Any]]
    admit: Required[Callable[[Any, Any], Any]]
    canSkip: Required[Callable[[Any, Any], Any]]
    canRebind: Required[Callable[[Any, Any, Any, Any, Any], Any]]
    replay: Required[Literal["never", "pure-read-only"]]
    clarify: NotRequired[Callable[[Any, Any], Any]]
    complete: Required[Callable[[Any, Any], Any]]


class WorkflowSlot(Protocol):
    """模块分配的原生值类型身份（``workflow-slots.ts:28-31``）。"""

    @property
    def id(self) -> str: ...

    @property
    def accepts(self) -> Callable[[Any], bool]: ...


class WorkflowSlotReader(Protocol):
    """仅在本次同步输入/投影回调内借用的读取器（``workflow-slots.ts:37-39``）。"""

    def read(self, name: str, slot: Any) -> Outcome: ...


class WorkflowSlotWriter(Protocol):
    """仅在本次同步输出回调内借用的暂存写入器（``workflow-slots.ts:45-47``）。"""

    def put(self, name: str, slot: Any, value: Any) -> Outcome: ...
