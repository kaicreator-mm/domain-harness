"""外部工作流合同类型（移植 standard-external-workflow.ts:11-31）。

字段名保持 TS 原样（``contract`` / ``revision`` / ``packagePin`` / ``correlation`` /
``parentRun`` / ``parentScope`` / ``childRun`` / ``childScope`` / ``input`` / ``outcome``）。
工作流六态结果复用 ``domain_harness.actor._outcome`` 的形状（dict），额度类型复用
``domain_harness.session.WorkflowLimits``。含 ``TypedDict`` 的模块不使用
``from __future__ import annotations``（避免运行期字符串化）。
"""
from typing import Any, Callable, Protocol, TypedDict, runtime_checkable

from domain_harness.session import WorkflowLimits

#: 业务 ``handle`` 回调返回的六态结果（TS ``StandardWorkflowOutcome<StandardJsonValue>``）。
WorkflowOutcome = Any


@runtime_checkable
class WorkflowTransport(Protocol):
    """可信宿主提供的有界请求响应传输；不保证远端效果取消
    （TS ``WorkflowTransport = (request, signal) => Promise<unknown>``，:26）。"""

    def __call__(self, request: "WorkflowCall", signal: Any) -> Any:
        """返回 awaitable（TS ``Promise<unknown>``）；任何可等待对象均可。"""
        ...


class WorkflowIdentity(TypedDict):
    """业务声明的外部 Workflow 合同、修订及包指纹（standard-external-workflow.ts:11）。"""

    contract: str
    revision: str
    packagePin: str


class WorkflowCall(WorkflowIdentity):
    """外部调用与父运行、作用域关联（standard-external-workflow.ts:16）。"""

    correlation: str
    parentRun: str
    parentScope: str
    input: Any


class WorkflowReply(WorkflowIdentity):
    """外部子运行、作用域与实际结果（standard-external-workflow.ts:21）。"""

    correlation: str
    parentRun: str
    parentScope: str
    childRun: str
    childScope: str
    outcome: WorkflowOutcome


class WorkflowEndpointOptions(TypedDict):
    """独立子任务预算及宿主授权、领域执行回调（standard-external-workflow.ts:31）。"""

    identity: WorkflowIdentity
    limits: WorkflowLimits
    authorize: Callable[[WorkflowCall], bool]
    handle: Callable[[Any, Any], Any]
