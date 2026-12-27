"""M02 测试辅助：把 ``ts/scenarios.mjs`` 的声明式描述符在 Python 侧等价构造。

与 TS 端共享同一份 ``record.input``（TV）与 ``record.doubles``（``effect-counter``/
``recording-log``），不从候选输出反推预期。``args`` 依次为 request / adapter 描述符 /
root 描述符 / current 描述符（与 TS ``runTyped`` 相同的位置语义）；``infer`` 调用计数、
宿主回调计数走内建 ``effect-counter`` 替身，``record_decision`` 全载荷（``occurrenceRef``
只比较 UUID-v4 形状）与交给 ``infer`` 的投影走内建 ``recording-log`` 替身。

导入本模块不会导入 ``domain_harness.typed``（候选在测试函数内按需导入）。
"""
from __future__ import annotations

import asyncio
import re
from typing import Any

from dh_oracle.doubles import Context
from dh_oracle.tagged import UNDEFINED as ORACLE_UNDEFINED

UUID_V4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


class _DomainError(Exception):
    """与 JS ``new Error(message)`` 等价的业务异常（只被候选捕获为失败对象，从不外泄）。"""


def _is_oracle_undefined(value: Any) -> bool:
    return value is None or value is ORACLE_UNDEFINED


class _FakeSignal:
    """W02 ``SessionAbortSignal`` 的确定性最小实现：``aborted`` + 一次性监听 + ``reason``。"""

    def __init__(self) -> None:
        self._aborted = False
        self.reason: Any = None
        self._listeners: list[tuple[Any, bool]] = []

    @property
    def aborted(self) -> bool:
        return self._aborted

    def add_event_listener(self, event: str, listener: Any, *, once: bool = False) -> None:
        self._listeners.append((listener, bool(once)))

    def remove_event_listener(self, event: str, listener: Any) -> None:
        self._listeners = [(cb, flag) for cb, flag in self._listeners if cb is not listener]

    def _fire(self, reason: Any = None) -> None:
        if self._aborted:
            return
        self._aborted = True
        self.reason = reason
        for listener, once in list(self._listeners):
            if once:
                self.remove_event_listener("abort", listener)
            listener()


class _FakeController:
    """TS ``AbortController`` 的确定性最小实现（场景编排根取消用）。"""

    def __init__(self) -> None:
        self.signal = _FakeSignal()

    def abort(self, reason: Any = None) -> None:
        self.signal._fire(reason)


async def _wait_aborted(signal: Any) -> None:
    """供遵守取消合同的适配器等待组合信号取消（订阅 + 竞态兜底，与 TS 一侧语义相同）。"""
    if signal.aborted:
        return
    woken = asyncio.Event()
    signal.add_event_listener("abort", woken.set, once=True)
    if signal.aborted:
        woken.set()
    await woken.wait()


def _projection_frozen_flag(projection: Any) -> bool:
    """TS 录制端记录 ``Object.isFrozen(projection)``（standard-typed-decision.ts:75-76）。

    A02 ``snapshot_json`` 的 Python 副本按其 README 已解释差异不冻结，但元素同样只交给
    适配器一份私有新副本；replay 端把该标志按 TS 合同形状投影（恰好四键的普通投影）。
    """
    return isinstance(projection, dict) and set(projection) == {"decisionId", "goal", "context", "candidates"}


def _candidates_frozen_flag(projection: Any) -> bool:
    """TS 录制端记录 ``Object.isFrozen(projection.candidates[0])``；候选项恰为 {id, definition}。"""
    candidates = projection.get("candidates") if isinstance(projection, dict) else None
    return isinstance(candidates, list) and len(candidates) > 0 and all(
        isinstance(candidate, dict) and set(candidate) == {"id", "definition"} for candidate in candidates)


def _materialize(value: Any, env: dict[str, Any]) -> Any:
    if isinstance(value, list):
        return [_materialize(item, env) for item in value]
    if isinstance(value, dict):
        special = value.get("$special")
        if isinstance(special, str):
            if special == "nan":
                return float("nan")
            if special == "inf":
                return float("inf")
            if special == "undef":
                return ORACLE_UNDEFINED
            if special == "cyclic":
                cyclic: dict[str, Any] = {}
                cyclic["self"] = cyclic
                return cyclic
            if special == "big-string":
                return "x" * int(value["n"])
            raise AssertionError(f"UNKNOWN_SPECIAL {special}")
        return {key: _materialize(item, env) for key, item in value.items()}
    return value


async def _settle_infer(spec: dict[str, Any], signal: Any, env: dict[str, Any]) -> Any:
    """``infer`` 描述符的六种模式（与 TS 端 ``settle`` 相同的语义与次序）。"""
    mode = spec["mode"]
    if mode == "abort-root":
        env["controller"].abort()
    if mode in ("wait-abort", "abort-root", "late-cancel"):
        await _wait_aborted(signal)
        if mode == "late-cancel":
            # 适配器超时定时器已先触发，这里再取消根：结算时两个取消源都已发生。
            env["controller"].abort()
        if spec.get("then") == "throw":
            raise _DomainError(str(spec.get("message", "PRIVATE")))
        return _materialize(spec.get("value"), env)
    if mode == "throw-sync":
        raise _DomainError(str(spec.get("message", "PRIVATE")))
    if mode == "reject":
        # TS 返回已拒绝的 Promise：await infer 的协程在等待点抛出（观察与同步抛出一致）。
        raise _DomainError(str(spec.get("message", "PRIVATE")))
    return _materialize(spec.get("value"), env)


class _FakeAdapter:
    """适配器描述符的具体化；``infer`` 以绑定方法供元素保存（ctor-infer-missing 缺省不设属性）。"""

    def __init__(self, spec: dict[str, Any], env: dict[str, Any]) -> None:
        self.id = spec.get("id")
        self.revision = spec.get("revision")
        limits_spec = spec.get("limits")
        raw_limits = limits_spec if isinstance(limits_spec, dict) else {}
        self.limits = {
            "requestBytes": raw_limits.get("requestBytes"),
            "responseBytes": raw_limits.get("responseBytes"),
            "timeoutMs": raw_limits.get("timeoutMs"),
        }
        # HYG2：TS 展开按「键存在」透传（{...adapterFields}），显式 null 是已声明的非法语义
        # → 元素构造期拒绝；只有键缺失才不设属性（`=== undefined` 豁免）。
        if "scoreSemantics" in spec:
            self.scoreSemantics = spec["scoreSemantics"]
        infer_spec = spec.get("infer")
        if not _is_oracle_undefined(infer_spec):
            self._infer_spec = infer_spec
            self._env = env
            self.infer = self._infer

    def _infer(self, projection: Any, signal: Any) -> Any:
        env = self._env
        env["counts"]["infer"] += 1
        env["fx"].effect("infer")
        env["log"].log("infer", {
            "projection": projection,
            "frozen": _projection_frozen_flag(projection),
            "candidateFrozen": _candidates_frozen_flag(projection),
        })
        return _settle_infer(self._infer_spec, signal, env)


class _FakeRoot:
    """宿主根的确定性最小实现：只含元素可用的三个成员 + ``apply_action`` 动作映射钩子。"""

    def __init__(self, spec: dict[str, Any], env: dict[str, Any], controller: _FakeController) -> None:
        self.signal = controller.signal
        self._spec = spec
        self._env = env

    def record_decision(self, decision_input: dict[str, Any]) -> dict[str, Any]:
        env = self._env
        env["counts"]["recordDecision"] += 1
        env["fx"].effect("recordDecision")
        payload = dict(decision_input)
        ref = payload.get("occurrenceRef")
        if isinstance(ref, str) and UUID_V4.match(ref):
            payload["occurrenceRef"] = "<uuid-v4>"
        env["log"].log("record", payload)
        if self._spec.get("admitDecision") is False:
            return {"status": "FAILED",
                    "reason": {"code": "WORKFLOW_CONTROL_REQUIRED", "message": "WORKFLOW_CONTROL_REQUIRED"}}
        return {"status": "COMPLETE", "value": env["counts"]["recordDecision"]}

    async def invoke_outcome(self, action: Any) -> dict[str, Any]:
        env = self._env
        env["counts"]["invokeOutcome"] += 1
        env["fx"].effect("invokeOutcome")
        if self._spec.get("refuseOutcome") is True:
            return {"status": "FAILED",
                    "reason": {"code": "WORKFLOW_SCOPE_CLOSED", "message": "WORKFLOW_SCOPE_CLOSED"}}
        return await action()

    def apply_action(self, candidate_id: Any) -> dict[str, Any]:
        env = self._env
        env["counts"]["applyAction"] += 1
        env["fx"].effect("applyAction")
        return {"action": "map-effect", "candidateId": candidate_id}


def _build_current(spec: dict[str, Any], env: dict[str, Any]) -> Any:
    counts = env["counts"]
    fx = env["fx"]
    state = {"call": 0}

    def current() -> Any:
        counts["current"] += 1
        fx.effect("current")
        mode = spec.get("mode", "const")
        if mode == "throw":
            raise _DomainError(str(spec.get("message", "PRIVATE")))
        if mode == "sequence":
            values = spec["values"]
            value = values[min(state["call"], len(values) - 1)]
            state["call"] += 1
            return value
        return spec.get("value")

    return current


def run_python_candidate(scenario: str, ctx: Context, args: list[Any]) -> Any:
    """解释一条记录的 ``input`` 并驱动 Python 候选；返回可等待的 ``{outcome, counts}`` 投影。

    与 TS ``runTyped`` 同构；异步裁决在 ``observe`` 的 ``asyncio.run`` 内结算。
    """
    from domain_harness.typed import TypedDecisionElement

    request = args[0] if len(args) > 0 else None
    adapter_spec = args[1] if len(args) > 1 and not _is_oracle_undefined(args[1]) else {}
    root_spec = args[2] if len(args) > 2 and isinstance(args[2], dict) else {}
    current_spec = args[3] if len(args) > 3 and isinstance(args[3], dict) else {"mode": "const", "value": True}

    counts = {"infer": 0, "current": 0, "recordDecision": 0, "invokeOutcome": 0, "applyAction": 0}
    env = {"counts": counts, "fx": ctx.doubles["fx"], "log": ctx.doubles["log"], "controller": None}
    controller = _FakeController()
    env["controller"] = controller
    if root_spec.get("abortBefore") is True:
        controller.abort()

    adapter = _FakeAdapter(adapter_spec, env)
    element = TypedDecisionElement(adapter)
    if adapter_spec.get("noDecide") is True:
        return {"outcome": {"status": "CONSTRUCTED"}, "counts": dict(counts)}

    root = _FakeRoot(root_spec, env, controller)
    current = _build_current(current_spec, env)

    async def _run() -> dict[str, Any]:
        outcome = await element.decide(root, request, current)
        return {"outcome": outcome, "counts": dict(counts)}

    return _run()
