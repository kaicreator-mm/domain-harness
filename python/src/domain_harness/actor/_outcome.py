"""六态工作流结果判别联合（移植 standard-workflow.ts:13-18 ``StandardWorkflowOutcome``）。

只允许 ``COMPLETE`` 携带 ``value``；``REJECT`` / ``ASK`` / ``WAIT`` / ``UNKNOWN`` / ``FAILED``
携带 ``reason: {code, message}``。字段名与 TS 完全一致。
"""
from __future__ import annotations

from typing import Generic, Literal, TypeAlias, TypedDict, TypeVar, Union

OutputT = TypeVar("OutputT")

#: 六态状态字面量。
WorkflowStatus = Literal["COMPLETE", "REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"]

#: 非完成结果的状态字面量。
NonCompleteStatus = Literal["REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"]

WORKFLOW_EXECUTION_FAILED = "WORKFLOW_EXECUTION_FAILED"
WORKFLOW_STOPPED = "WORKFLOW_STOPPED"


class WorkflowComplete(TypedDict, Generic[OutputT]):
    """唯一允许携带业务输出的终态结果。"""

    status: Literal["COMPLETE"]
    value: OutputT


class WorkflowReason(TypedDict):
    """非完成结果的原因载荷（字段名保持 ``code`` / ``message``）。"""

    code: str
    message: str


class WorkflowNonComplete(TypedDict):
    """非完成终态：REJECT / ASK / WAIT / UNKNOWN / FAILED。"""

    status: NonCompleteStatus
    reason: WorkflowReason


#: 六态判别联合：``{status: 'COMPLETE', value}`` 或 ``{status: 其它五态, reason}``。
StandardWorkflowOutcome: TypeAlias = Union[WorkflowComplete[OutputT], WorkflowNonComplete]


def workflow_failure(code: Literal["WORKFLOW_EXECUTION_FAILED", "WORKFLOW_STOPPED"]) -> WorkflowNonComplete:
    """复现 ``XStateWorkflowElement.failed``（standard-workflow.ts:48-59）的固定文案。"""
    return {
        "status": "FAILED",
        "reason": {
            "code": code,
            "message": "Workflow stopped before completion" if code == WORKFLOW_STOPPED else "Workflow execution failed",
        },
    }


__all__ = [
    "NonCompleteStatus",
    "StandardWorkflowOutcome",
    "WORKFLOW_EXECUTION_FAILED",
    "WORKFLOW_STOPPED",
    "WorkflowComplete",
    "WorkflowNonComplete",
    "WorkflowReason",
    "WorkflowStatus",
    "workflow_failure",
]
