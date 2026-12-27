"""ExternalWorkflowElement（移植 standard-external-workflow.ts:72-92）。

父任务拥有外部调用；无自动重试或分布式共享预算。仅接纳真实关联响应及调用方已验证的结果。
整个函数体包在 ``root.invoke_outcome(async () => {...})`` 里（预算先于 action 扣 1 call + 1
step）；action 内部 ``try/except`` 把一切异常收敛为 ``UNKNOWN/WORKFLOW_TRANSPORT_UNPROVEN``；
``invoke_outcome`` 自身的预算/会话级拒绝发生在 action 之外，返回六态 ``FAILED`` 且无副作用
（CTRL-ERR-9 (3)）。
"""
import inspect
import uuid
from typing import Any

from domain_harness.base import UNDEFINED
from domain_harness.base._json import snapshot_json
from domain_harness.base._sentinel import is_undefined

from ._checks import is_id, matches, plain_object, stop, valid_identity, valid_outcome
from ._endpoint import SNAPSHOT_MAX
from ._errors import _error


class ExternalWorkflowElement:
    """TS ``ExternalWorkflowElement``（:72-92）；构造校验与 ``invoke`` 逐行对齐。"""

    def __init__(self, identity: Any, transport: Any = UNDEFINED) -> None:
        # TS :74-75 先求值 ``validIdentity(identity)``：null/undefined 在读属性处抛 V8 TypeError。
        if not valid_identity(identity):
            raise _error("WORKFLOW_CALL_CONFIG")
        # JS 缺参即 undefined：``typeof undefined !== 'function'`` → WORKFLOW_CALL_CONFIG。
        if is_undefined(transport) or not callable(transport):
            raise _error("WORKFLOW_CALL_CONFIG")
        self._identity: dict = dict(identity)
        self._transport = transport

    async def invoke(self, root: Any, input: Any, current: Any, verify: Any) -> dict:
        """TS ``invoke``（:78-90）：返回六态；异常通道收敛为 UNKNOWN。"""

        async def action() -> dict:
            try:
                # :81 signal 分支照合同保留（native 会话不可达，见 README 已解释差异）。
                if root.signal.aborted or current() is not True:
                    return stop("UNKNOWN", "WORKFLOW_CALL_STALE")
                q = {
                    **self._identity,
                    "correlation": str(uuid.uuid4()),
                    "parentRun": root.run_id,
                    "parentScope": root.scope_id,
                    "input": snapshot_json(input, SNAPSHOT_MAX),
                }
                pending = self._transport(q, root.signal)
                if inspect.isawaitable(pending):
                    pending = await pending
                reply = snapshot_json(pending, SNAPSHOT_MAX)
                # :84 回执校验：身份一致、关联三字段逐一相等、childRun/childScope 过 id() 且
                # 各自不等于父运行/父作用域（各自对应比较，无交叉比较——CTRL-ERR-9 (2)）、
                # outcome 是合法六态。校验失败时 current() 只被调用过 1 次（首查）。
                if (
                    not plain_object(reply)
                    or not matches(reply, q)
                    or reply.get("correlation") != q["correlation"]
                    or reply.get("parentRun") != q["parentRun"]
                    or reply.get("parentScope") != q["parentScope"]
                    or not is_id(reply.get("childRun"))
                    or not is_id(reply.get("childScope"))
                    or reply.get("childRun") == q["parentRun"]
                    or reply.get("childScope") == q["parentScope"]
                    or not valid_outcome(reply.get("outcome"))
                ):
                    return stop("UNKNOWN", "WORKFLOW_REPLY_UNPROVEN")
                if root.signal.aborted or current() is not True:
                    return stop("UNKNOWN", "WORKFLOW_CALL_STALE")
                outcome = reply["outcome"]
                # :87 ``verify(...) !== true``：严格 True 才放行。
                if outcome["status"] == "COMPLETE" and verify(outcome["value"], reply) is not True:
                    return stop("UNKNOWN", "WORKFLOW_RESULT_UNPROVEN")
                return outcome
            except Exception:
                # :89 catch-all 仅覆盖 action 内部（CTRL-ERR-9 (3)）。
                return stop("UNKNOWN", "WORKFLOW_TRANSPORT_UNPROVEN")

        return await root.invoke_outcome(action)
