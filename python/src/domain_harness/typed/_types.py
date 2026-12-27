"""M02 类型化决策的结构类型声明（TypedDict / Protocol）。

移植 ``standard-typed-decision.ts:7-43`` 的四个类型与适配器合同，字段名保持 TS 原样。
含 ``TypedDict`` / ``NotRequired``，故本模块不写 ``from __future__ import annotations``
（它会让运行时标记退化为字符串）。根窄 Protocol ``DecisionHost`` 只含本元素使用的三个
宿主成员（L2 §1：依赖只指向已完成前置，本模块不导入 ``domain_harness.session``）。
"""
from typing import Any, Awaitable, Literal, NotRequired, Protocol, TypeAlias, TypedDict, runtime_checkable

from domain_harness.actor._outcome import StandardWorkflowOutcome


class TypedDecisionCandidate(TypedDict):
    """候选集合元素（TS 内联 ``{id; definition}``，standard-typed-decision.ts:15）。"""

    id: str
    definition: str


class TypedDecisionProjection(TypedDict):
    """非对话决策适配器收到的语义投影，不包含运行或资产引用（:7-16）。"""

    decisionId: str
    goal: str
    context: Any
    candidates: list[TypedDecisionCandidate]


class TypedDecisionRequest(TypedDecisionProjection):
    """当前决策及业务提供的事实、计划、资产版本引用（:17-26）。"""

    revision: str
    factsRef: str
    planRef: str
    assetRefs: list[str]


class TypedDecisionChoice(TypedDict):
    """类型化结果的选择分支（:31）。``score`` 为 TS 可选字段。"""

    kind: Literal["choice"]
    candidateId: str
    score: NotRequired[float]


class TypedDecisionAbstain(TypedDict):
    """类型化结果的弃权分支（:32），且合同要求恰好只有这一个键。"""

    kind: Literal["abstain"]


#: 类型化结果判别联合：只提出候选，不授权执行业务效果（:27-32）。
TypedDecisionResult: TypeAlias = TypedDecisionChoice | TypedDecisionAbstain


class TypedDecisionLimits(TypedDict):
    """适配器限额（TS 内联 ``Readonly<{requestBytes; responseBytes; timeoutMs}>``，:40）。"""

    requestBytes: int
    responseBytes: int
    timeoutMs: int


@runtime_checkable
class TypedDecisionAdapter(Protocol):
    """可信宿主提供的真实推理适配器，必须在取消后有界结算自身操作（:33-43）。

    TS 的 ``scoreSemantics?`` 可选字段在 Python 结构类型里声明为 ``str | None``：
    未声明语义的适配器以 ``None``（或省略属性）表示。
    """

    id: str
    revision: str
    limits: TypedDecisionLimits
    scoreSemantics: str | None

    def infer(self, projection: TypedDecisionProjection, signal: Any) -> Awaitable[Any]:
        """对隔离投影做一次推理；``signal`` 为组合取消信号，适配器必须遵守其取消合同。"""
        ...


class TypedDecisionSignal(Protocol):
    """取消信号最小视图（W01/W02 ``SessionAbortSignal`` 的 ``aborted`` + 一次性监听）。"""

    @property
    def aborted(self) -> bool:
        ...

    def add_event_listener(self, event: str, listener: Any, *, once: bool = False) -> None:
        ...

    def remove_event_listener(self, event: str, listener: Any) -> None:
        ...


@runtime_checkable
class DecisionHost(Protocol):
    """W02 ``NativeWorkflowContext`` 的窄视图：本元素只使用这三个成员。

    ``signal.aborted`` 查询取消；``invoke_outcome`` 在宿主预算内执行裁决回调并保留六态；
    ``record_decision`` 记录应用决策（返回六态）。依赖只指向已完成前置。
    """

    signal: Any

    def invoke_outcome(self, action: Any) -> Awaitable[StandardWorkflowOutcome[Any]]:
        ...

    def record_decision(self, decision_input: dict[str, Any]) -> StandardWorkflowOutcome[Any]:
        ...


class TypedDecisionRecord(TypedDict):
    """``record_decision`` 的输入形状（两次记录逐字段一致，:82-84 与 :106-108）。"""

    rule: str
    version: str
    applicability: str
    strategy: str
    strategyVersion: str
    factsRef: str
    guardRef: str
    occurrenceRef: str
    selected: str
    reason: str
    phase: Literal["selected", "verification"]
    verification: NotRequired[Literal["unknown"]]
    outcomeStatus: NotRequired[str]
