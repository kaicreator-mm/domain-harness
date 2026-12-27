"""M01 元素（移植 ``packages/domain-harness/src/model.ts``，行号以 TS 基线 7775242a 为准）。

``ModelElement`` 是受控单轮原生模型 Element：不自动执行工具、不持久化、不重试
（``retryable`` 只是把标记交给会话）。``generate`` 只使用根上下文的 ``run_id`` /
``scope_id`` 与 W02 的 ``managed_model_call``（stamp/attempt/新鲜度回调/取消信号与
预算结算），在模块内定义只含这些成员的窄 ``Protocol`` 做结构匹配。

TS ``let generatePrepared + static {}`` 的晚绑定注入点：``set_prepared_request_reader(fn)``
供 D04 登记其 ``read_prepared_memory_request`` / ``current_memory_context`` 实现；
M01 不导入 ``domain_harness.memory``（L2 §5：D04 读取 M01，避免反向依赖）。
内部生成函数接受可选的 ``projection``（内存上下文投影）：无投影时 ``context_current()``
恒为真，有投影时交给已登记的检查器。
"""
from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from typing import Any, Protocol

from domain_harness.base import ModelJsonError, invalid, object as as_object, parse_json
from domain_harness.base._sentinel import UNDEFINED, is_undefined
from domain_harness.http import request_http
from domain_harness.session._composition import managed_model_call

from ._contract import ModelRequest, ModelTurn
from ._wire import (
    decode,
    model_plan,
    prepare,
    register_model_json,
    turns,
    unavailable,
    usage,
)

FAILED_MESSAGE = "Model request did not complete"


class ModelRootProtocol(Protocol):
    """``NativeWorkflowContext`` 的窄视图：M01 只依赖这两个成员。

    ``managed_model_call(root, profile, request, prepare_fn, execute_fn, memory_bound)``
    是 W02 的模块级函数，经 ``domain_harness.session`` 直接导入，不是根的成员。
    """

    @property
    def run_id(self) -> str: ...

    @property
    def scope_id(self) -> str: ...


def failed_outcome(code: str) -> dict[str, Any]:
    """``model.ts:12``：所有模型失败共用 ``{code, message: 'Model request did not complete'}``。"""
    return {"status": "FAILED", "reason": {"code": code, "message": FAILED_MESSAGE}}


def safe_code(error: BaseException) -> str:
    """``model.ts:13``：``/``^MODEL_[A-Z_]+$``/`` 命中才透传，否则 ``MODEL_EXECUTION_FAILED``。"""
    code = getattr(error, "code", None)
    if isinstance(code, str) and re.fullmatch(r"MODEL_[A-Z_]+", code) is not None:
        return code
    return "MODEL_EXECUTION_FAILED"


class _TimerSignal:
    """``AbortSignal.timeout(ms)`` 镜像：单调截止，到期后恒为 aborted。"""

    def __init__(self, delay_ms: int) -> None:
        self._loop = asyncio.get_running_loop()
        self._deadline = self._loop.time() + delay_ms / 1000.0

    @property
    def aborted(self) -> bool:
        return self._loop.time() >= self._deadline


class _AnySignal:
    """``AbortSignal.any([external, timer])`` 镜像。"""

    def __init__(self, signals: list[Any]) -> None:
        self._signals = signals

    @property
    def aborted(self) -> bool:
        return any(bool(getattr(s, "aborted", False)) for s in self._signals)


_prepared_request_reader: Callable[[Any, Any], Any] | None = None
_memory_context_check: Callable[[Any, Any], bool] | None = None


def set_prepared_request_reader(fn: Callable[[Any, Any], Any], *, context_check: Callable[[Any, Any], bool] | None = None) -> None:
    """D04 晚绑定注入点：登记 prepared 内存请求读取器（及可选的上下文新鲜度检查器）。"""
    global _prepared_request_reader, _memory_context_check
    _prepared_request_reader = fn
    if context_check is not None:
        _memory_context_check = context_check


class ModelElement:
    """受控单轮原生模型 Element（``model.ts:15-80``）；不自动执行工具、不持久化、不重试。"""

    __slots__ = ("_profile",)

    def __init__(self, profile: Any) -> None:
        # TS 构造期即捕获（captureProfile 抛错则构造失败）。
        from ._wire import capture_profile

        self._profile = capture_profile(profile)

    async def generate(self, root: ModelRootProtocol, request: ModelRequest) -> dict[str, Any]:
        """``model.ts:22-24``：公开入口，委托内部生成（无内存投影）。"""
        return await self._generate(root, request)

    async def _generate(self, root: Any, request: Any, projection: Any = UNDEFINED) -> dict[str, Any]:
        profile = self._profile
        context_check = _memory_context_check

        def context_current() -> bool:
            if is_undefined(projection) or projection is None:
                return True
            return context_check is not None and bool(context_check(root, projection))

        accepted: dict[str, Any] | None = None
        accepted_stamp = ""
        accepted_prefix = ""
        plan = model_plan(root)
        try:
            def prepare_fn(stamp: str, output: int) -> dict[str, Any]:
                try:
                    prepared = prepare(profile, request, root.run_id, root.scope_id, stamp)
                    if prepared["outputLimit"] == output:
                        return {"status": "COMPLETE", "value": prepared}
                    return failed_outcome("MODEL_OUTPUT_LIMIT")
                except ModelJsonError as error:
                    return failed_outcome(safe_code(error))

            async def execute_fn(
                request_id: str, attempt: int, check: Callable[[], bool], signal: Any, stamp: str, prepared: dict[str, Any]
            ) -> dict[str, Any]:
                nonlocal accepted, accepted_stamp, accepted_prefix
                observed: dict[str, Any] = dict(unavailable)

                def fail(code: str, retryable: bool = False) -> dict[str, Any]:
                    return {"outcome": failed_outcome(code), "usage": observed, "retryable": retryable}

                timer = _TimerSignal(profile["limits"]["timeoutMs"])
                abort = _AnySignal([signal, timer])
                try:
                    # model.ts:48-49 取消与上下文新鲜度
                    if not check() or abort.aborted:
                        return fail("MODEL_CANCELLED")
                    if not context_current():
                        return fail("MODEL_CONTEXT_STALE")
                    # model.ts:50-53 凭据获取与形状校验
                    try:
                        credential = profile["credential"]()
                        if asyncio.iscoroutine(credential) or asyncio.isfuture(credential):
                            credential = await credential
                    except Exception:
                        return fail("MODEL_CREDENTIAL_FAILED", True)
                    if abort.aborted or not check():
                        return fail("MODEL_CANCELLED")
                    if (
                        not isinstance(credential, str)
                        or not credential
                        or len(credential.encode("utf-8")) > 8192
                        or re.search(r"[\r\n]", credential) is not None
                    ):
                        return fail("MODEL_CREDENTIAL_FAILED", True)
                    # model.ts:54-56 凭据只进协议头
                    headers: dict[str, str] = {"content-type": "application/json"}
                    if profile["protocol"] == "openai-chat":
                        headers["authorization"] = "Bearer " + credential
                    else:
                        headers["x-api-key"] = credential
                        headers["anthropic-version"] = profile["anthropicVersion"]
                    if not context_current() or abort.aborted:
                        return fail("MODEL_CONTEXT_STALE")
                    # model.ts:58 复用 B07 requestHttp（model=True：非 2xx 不读体）
                    response = await request_http(
                        {**profile["limits"], "allowTrustedHttp": True},
                        {"url": profile["endpoint"], "method": "POST", "headers": headers, "body": prepared["body"]},
                        abort,
                        True,
                    )
                    status = response["status"]
                    if status < 200 or status >= 300:
                        # model.ts:59-61 状态码分界（429/5xx 交给会话可重试）
                        if 300 <= status < 400:
                            return fail("MODEL_REDIRECT")
                        if status == 429:
                            return fail("MODEL_RATE_LIMIT", True)
                        if status in (401, 403):
                            return fail("MODEL_AUTH_FAILED")
                        if status >= 500:
                            return fail("MODEL_PROVIDER_FAILED", True)
                        return fail("MODEL_HTTP_FAILED")
                    raw = response["body"]
                    data = parse_json(raw, profile["limits"]["responseBytes"])
                    observed = usage(profile, as_object(data).get("usage", UNDEFINED))
                    if observed["output"] is not None and observed["output"] > prepared["outputLimit"]:
                        return fail("MODEL_OUTPUT_OVERRUN")
                    if abort.aborted or not check():
                        return fail("MODEL_CANCELLED")
                    if not context_current():
                        return fail("MODEL_CONTEXT_STALE")
                    accepted = decode(profile, data, prepared, request_id, attempt, observed)
                    accepted_stamp = stamp
                    accepted_prefix = prepared["prefix"]
                    return {"outcome": {"status": "COMPLETE", "value": accepted["turn"]}, "usage": observed, "retryable": False}
                except Exception as error:  # model.ts:70 异常通道裁决顺序
                    retryable = (not getattr(signal, "aborted", False)) and timer.aborted
                    if getattr(signal, "aborted", False):
                        return fail("MODEL_CANCELLED")
                    if timer.aborted:
                        return fail("MODEL_TIMEOUT", retryable)
                    if str(error) == "HTTP_BYTE_LIMIT":
                        return fail("MODEL_BYTE_LIMIT")
                    return fail(safe_code(error))

            result = await managed_model_call(root, profile, request, prepare_fn, execute_fn, projection is not None and not is_undefined(projection))
            # model.ts:72-77 COMPLETE 之后上下文过期优先；接纳才登记 turns 与提案来源。
            if result["status"] == "COMPLETE" and not context_current():
                return failed_outcome("MODEL_CONTEXT_STALE")
            if result["status"] == "COMPLETE" and accepted is not None:
                turns.set(
                    result["value"],
                    {
                        "profile": profile,
                        "runId": root.run_id,
                        "scopeId": root.scope_id,
                        "wire": accepted["wire"],
                        "turn": result["value"],
                        "stamp": accepted_stamp,
                        "prefix": accepted_prefix,
                    },
                )
                register_model_json(result["value"], root.run_id, root.scope_id, plan)
            return result
        except Exception:
            return failed_outcome("MODEL_EXECUTION_FAILED")
