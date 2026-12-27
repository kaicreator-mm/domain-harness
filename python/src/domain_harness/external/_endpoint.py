"""WorkflowEndpointElement（移植 standard-external-workflow.ts:48-66）。

可信宿主入口：独立子任务会话、有界 JSON、显式授权。端点归属、认证及持久效果由宿主或业务
负责——本 Element 不做认证，只调用 ``authorize``。校验失败走异常通道
（``WORKFLOW_ENDPOINT_CONFIG`` / ``WORKFLOW_REQUEST_DENIED`` / ``WORKFLOW_CHILD_OUTCOME``），
``snapshot_json`` 的 ``MODEL_*`` 异常不捕获。
"""
from typing import Any

from domain_harness.base._json import snapshot_json
from domain_harness.base._sentinel import is_undefined
from domain_harness.session import StandardWorkflowSession

from ._checks import (
    _PACKAGE_PIN_RE,
    is_id,
    matches,
    plain_object,
    property_read_type_error,
    valid_outcome,
)
from ._errors import _error

SNAPSHOT_MAX = 65536
_ID_MAX = 1024


def _identity_checked(value: Any) -> bool:
    """TS ``validIdentity(options.identity)``（:33,50）：null/undefined 在读属性处抛 V8 TypeError。"""
    if value is None:
        raise property_read_type_error(None, "contract") from None
    if is_undefined(value):
        raise property_read_undefined_error() from None
    if not isinstance(value, dict):
        # 数字/字符串/布尔/数组读取 ``.contract`` 得 undefined（包装对象语义），返回 False → CONFIG。
        return False
    return (
        is_id(value.get("contract"))
        and is_id(value.get("revision"))
        and isinstance(value.get("packagePin"), str)
        and _PACKAGE_PIN_RE.fullmatch(value["packagePin"]) is not None
    )


def property_read_undefined_error() -> TypeError:
    return TypeError("Cannot read properties of undefined (reading 'contract')")


class WorkflowEndpointElement:
    """TS ``WorkflowEndpointElement``（:48-66）；构造校验与 ``handle(raw)`` 逐行对齐。"""

    def __init__(self, options: Any) -> None:
        # TS :50-51 先求值 ``options.identity``；options 为 null/undefined 时在读属性处抛 TypeError。
        if options is None or is_undefined(options):
            raise property_read_type_error(options, "identity") from None
        if not isinstance(options, dict):
            # 数字等包装对象读取 ``.identity`` 得 undefined → validIdentity(undefined) 抛 TypeError。
            raise property_read_undefined_error()
        if "identity" not in options:
            raise property_read_undefined_error()
        if not _identity_checked(options["identity"]):
            raise _error("WORKFLOW_ENDPOINT_CONFIG")
        if not callable(options.get("authorize")) or not callable(options.get("handle")):
            raise _error("WORKFLOW_ENDPOINT_CONFIG")
        # TS :52 ``Object.freeze({...options, identity: freeze(...), limits: freeze(...)})``；
        # Python 侧存浅拷贝（不可变性差异见 README）。
        self._identity: dict = dict(options["identity"])
        limits_value = options.get("limits")
        # TS ``{...options.limits}``：null/undefined 展开为 {}。
        self._limits: dict = dict(limits_value) if isinstance(limits_value, dict) else {}
        self._authorize = options["authorize"]
        self._handle = options["handle"]

    async def handle(self, raw: Any) -> Any:
        """TS ``handle``（:54-65）：快照 → 逐项拒绝校验 → 子会话 → 回执再快照。"""
        q = snapshot_json(raw, SNAPSHOT_MAX)
        identity = self._identity
        structure_ok = (
            plain_object(q)
            and matches(q, identity)
            and is_id(q.get("correlation"))
            and is_id(q.get("parentRun"))
            and is_id(q.get("parentScope"))
            and "input" in q
        )
        # :57 ``!o.authorize(q)``：假值判断——返回任何真值都放行（CTRL-ERR-9 (1)）。
        if not structure_ok or not self._authorize(q):
            raise _error("WORKFLOW_REQUEST_DENIED")
        request = q
        captured: dict[str, str] = {"runId": "", "scopeId": ""}

        def action(root: Any) -> Any:
            captured["runId"] = root.run_id
            captured["scopeId"] = root.scope_id
            return self._handle(request["input"], root)

        outcome = await StandardWorkflowSession(self._limits).run(action)
        # :63 ``!childRun || !childScope || !validOutcome(outcome)``——run 在 root 创建前的
        # limits/预算拒绝使 childRun 保持 ''，同样落入 WORKFLOW_CHILD_OUTCOME。
        if not captured["runId"] or not captured["scopeId"] or not valid_outcome(outcome):
            raise _error("WORKFLOW_CHILD_OUTCOME")
        reply = {
            **identity,
            "correlation": request["correlation"],
            "parentRun": request["parentRun"],
            "parentScope": request["parentScope"],
            "childRun": captured["runId"],
            "childScope": captured["scopeId"],
            "outcome": outcome,
        }
        return snapshot_json(reply, SNAPSHOT_MAX)
