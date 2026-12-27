"""交互移植（逐行对齐 TS ``packages/domain-harness/src/standard-interaction.ts`` @ ``7775242a``）。

``InteractionElement`` 为 API.tsv 根导出；``InteractionDecision`` / ``InteractionEvent`` /
``InteractionScope`` 为类型声明。结果通道是工作流六态：``stop(status, code)`` 的 message
恒为 ``Interaction could not continue``（``standard-interaction.ts:40-42``）；``UNKNOWN`` 的
``INTERACTION_UNJOINED_WORK`` message 为 ``Interaction has unjoined work``（:217）。
取消、拒绝、重复、旧提示、换项目的响应都不得触发第二次处理；当前响应只处理一次。
"""
import asyncio
import inspect
import uuid
from typing import Any, Literal, NotRequired, Protocol, TypedDict, TypeAlias

from domain_harness.base import UNDEFINED
from domain_harness.base._sentinel import is_undefined
from domain_harness.interaction._clarification import ClarificationElement, map_clarification_response
from domain_harness.interaction._protocol import (
    InteractionError,
    InteractionPrompt,
    InteractionPromptSpec,
    InteractionRecord,
    InteractionResponse,
    InteractionSubmitResult,
    _get,
    make_prompt,
    read_response,
    response_data,
)
from domain_harness.session import StandardWorkflowSession
from domain_harness.session._composition import borrow_interaction_scope
from domain_harness.session._resource import SessionAbortController

#: TS ``stop`` 的固定 message（``standard-interaction.ts:40-42``）。
_STOP_MESSAGE = "Interaction could not continue"
#: TS ``UNKNOWN`` 专用 message（``standard-interaction.ts:217``）。
_UNJOINED_MESSAGE = "Interaction has unjoined work"

Outcome: TypeAlias = dict[str, Any]
#: 领域声明的失效键列表（``standard-interaction.ts:19-21`` 的 ``invalidate``）。
InvalidateKeys: TypeAlias = list[str]


# ---------------------------------------------------------------- 类型（API.tsv I02 声明）

class InteractionDecision(TypedDict):
    """领域分析的继续澄清或已确定意图（``standard-interaction.ts:18-21`` 判别联合收敛）。

    ``kind`` 为 ``ready`` 时带 ``intent``；为 ``clarify`` 时恰带 ``prompt`` 或 ``clarification``
    之一（两者同时存在或都不存在都会被拒绝）。``invalidate`` 存在即失效（``None`` 表示全部）。
    """

    kind: Literal["ready", "clarify"]
    intent: NotRequired[Any]
    state: NotRequired[Any]
    prompt: NotRequired[InteractionPromptSpec]
    clarification: NotRequired[ClarificationElement]
    invalidate: NotRequired[InvalidateKeys]


class InteractionEvent(TypedDict):
    """真实分析事件；只有绑定路径交付当前实际用户响应的领域键映射（``standard-interaction.ts:26-29``）。

    ``clarification`` 仅在绑定路径（上一轮发布的是 ``ClarificationElement``）的 response 事件上出现，
    取值为 ``Exclude<ClarificationResponse, {status: 'failed'}>``。
    """

    kind: Literal["initial", "response"]
    response: NotRequired[InteractionResponse]
    records: list[InteractionRecord]
    clarification: NotRequired[Any]


class InteractionScope(Protocol):
    """同一交互根中的分析、处理及取消信号（``standard-interaction.ts:34-39`` interface）。"""

    root: Any
    signal: Any

    def resolve(self, initial: Any, decide: Any) -> Any:
        """从初始状态出发循环分析；返回可等待的 ``Outcome<I>``（``standard-interaction.ts:37``）。"""
        ...

    def step(self, action: Any) -> Any:
        """在共享根额度内执行一个已进入的结果动作；返回可等待对象（``standard-interaction.ts:38``）。"""
        ...


# ---------------------------------------------------------------- 内部帮助（SI:40-50）

def _stop(status: str, code: str) -> Outcome:
    """TS ``stop``：``{status, reason: {code, message: 'Interaction could not continue'}}``。"""
    return {"status": status, "reason": {"code": code, "message": _STOP_MESSAGE}}


def _ok(value: Any) -> Outcome:
    """TS ``ok``：``{status: 'COMPLETE', value}``。"""
    return {"status": "COMPLETE", "value": value}


async def _await(value: Any) -> Any:
    """TS ``await`` 的再入语义：每次 await 至少再入一次微任务队列。

    JS 对任何值的 ``await`` 都产生至少一次微任务再入；Python 等待未挂起的协程不产生事件轮
    转换，因此本移植统一先等待值、再让步一轮，保证与 TS 记录的轮次敏感采样逐字节对齐。
    """
    if inspect.isawaitable(value):
        result = await value
        await asyncio.sleep(0)
        return result
    await asyncio.sleep(0)
    return value


def _observe_rejection_only(value: Any) -> None:
    """TS ``void Promise.resolve(returned).catch(() => undefined)``（``standard-interaction.ts:111-113``）。

    立即观察拒绝但不等待可能依赖自身 run 的通知；非可等待值（含 ``None`` 之外普通值）无可观察拒绝。
    """
    if not inspect.isawaitable(value):
        return
    loop = asyncio.get_running_loop()
    future = value if asyncio.isfuture(value) else loop.create_task(value)

    def _swallow(done: Any) -> None:
        if not done.cancelled():
            done.exception()

    future.add_done_callback(_swallow)


class _Pending:
    """一次待决等待（TS ``Pending`` 接口，``standard-interaction.ts:44-50``）。"""

    __slots__ = ("prompt", "notifying", "published", "captured", "future", "finish")

    def __init__(self, prompt: Any, future: "asyncio.Future[Outcome]") -> None:
        self.prompt = prompt
        self.notifying = True
        self.published = False
        self.captured: Any = None
        self.future = future
        self.finish: Any = None


def _resolved(value: Outcome) -> Any:
    """已完成的等待（TS ``Promise.resolve(value)`` 等价；不经 ``#track`` 登记）。"""
    future: "asyncio.Future[Outcome]" = asyncio.get_running_loop().create_future()
    future.set_result(value)
    return future


class _InteractionScope:
    """``InteractionScope`` 的具体实现（TS ``#runScope`` 冻结对象，``standard-interaction.ts:204-214``）。

    ``resolve`` / ``step`` 与 TS 一样返回可等待对象而非 async 方法：未 ``await`` 的调用
    （TS ``void scope.resolve(...)``）也必须真实启动操作并登记在途。
    """

    __slots__ = ("_element", "root", "signal")

    def __init__(self, element: "InteractionElement", root: Any) -> None:
        self._element = element
        self.root = root
        self.signal = element.signal

    def resolve(self, initial: Any, decide: Any) -> Any:
        return self._element._track(asyncio.ensure_future(self._element._resolve(self.root, initial, decide)))

    def step(self, action: Any) -> Any:
        element = self._element
        if element._phase != "running":
            return _resolved(_stop("FAILED", "INTERACTION_NOT_RUNNING"))
        if element._abort_controller.signal.aborted:
            return _resolved(_stop("REJECT", "CANCELLED"))
        return element._track(asyncio.ensure_future(element._root_invoke_outcome(self.root, action)))


# ---------------------------------------------------------------- InteractionElement（SI:52-258）

class InteractionElement:
    """一个逻辑意图的运行期交互；领域判断与授权始终由应用负责（``standard-interaction.ts:52``）。"""

    def __init__(self, options: Any = UNDEFINED) -> None:
        self._id = str(uuid.uuid4())  # intentId（TS randomUUID）
        self._abort_controller = SessionAbortController()
        notify = None
        if options is not None and not is_undefined(options):
            candidate = options.get("onPrompt")
            if candidate is not None and not is_undefined(candidate):
                notify = candidate
        self._notify = notify
        self._phase: str = "new"
        self._revision = 0
        self._pending: _Pending | None = None
        self._records: list[dict[str, Any]] = []
        self._resolving = False
        self._attachment: Any = None
        self._active: set[Any] = set()

    # -- 属性 ---------------------------------------------------------------

    @property
    def signal(self) -> Any:
        """自身取消信号（TS ``#abort.signal``；scope.signal 与 decide 收到的是同一个）。"""
        return self._abort_controller.signal

    # -- current / cancel / submit（SI:69-95）---------------------------------

    def current(self) -> Any:
        """已捕获响应时返回 ``None``，否则返回当前待决表单（``standard-interaction.ts:69``）。"""
        pending = self._pending
        if pending is None or pending.captured is not None:
            return None
        return pending.prompt

    def cancel(self) -> None:
        """终态或已取消则忽略；先清掉待决（阻止重入提交），最后触发取消（``SI:70-77``）。"""
        if self._phase == "terminal" or self._abort_controller.signal.aborted:
            return
        pending = self._pending
        self._pending = None
        if pending is not None and not pending.notifying:
            pending.finish(_stop("REJECT", "CANCELLED"))
        self._abort_controller.abort()

    def submit(self, input_value: Any) -> InteractionSubmitResult:
        """递交响应（``standard-interaction.ts:78-95``）；同一个等待只可捕获一次。"""
        pending = self._pending
        if (
            self._phase == "terminal"
            or self._abort_controller.signal.aborted
            or (pending is not None and pending.captured is not None)
        ):
            return {"accepted": False, "code": "ALREADY_SETTLED"}
        if pending is None:
            return {"accepted": False, "code": "NO_PENDING"}
        try:
            data = response_data(input_value)
            if data["intentId"] != pending.prompt["intentId"]:
                return {"accepted": False, "code": "WRONG_INTENT"}
            if data["revision"] != pending.prompt["revision"] or data["decisionKey"] != pending.prompt["decisionKey"]:
                return {"accepted": False, "code": "STALE_RESPONSE"}
            response = read_response(data, pending.prompt)
        except Exception:
            return {"accepted": False, "code": "INVALID_RESPONSE"}
        if self._attachment is not None and not self._attachment.admissible():
            return {"accepted": False, "code": "ALREADY_SETTLED"}
        if self._pending is not pending or pending.captured is not None or self._abort_controller.signal.aborted:
            return {"accepted": False, "code": "ALREADY_SETTLED"}
        pending.captured = response
        if not pending.notifying:
            pending.finish(_ok(response))
        return {"accepted": True}

    # -- #wait（SI:96-126）----------------------------------------------------

    async def _wait(self, prompt: Any) -> Outcome:
        """TS ``#wait``：建立待决、同步通知、发布暂停并在 ``finish`` 时解除。"""
        if self._abort_controller.signal.aborted:
            return _stop("REJECT", "CANCELLED")
        future: "asyncio.Future[Outcome]" = asyncio.get_running_loop().create_future()
        pending = _Pending(prompt, future)

        def finish(result: Outcome) -> None:
            if self._pending is pending:
                self._pending = None
            if pending.published:
                pending.published = False
                if self._attachment is not None:
                    self._attachment.waiting(False)
            if not future.done():
                future.set_result(result)

        pending.finish = finish
        self._pending = pending
        try:
            returned: Any = None
            if self._notify is not None:
                returned = self._notify(prompt, self)
            if returned is not None and not is_undefined(returned):
                # TS ``returned !== undefined``（SI:110）只区分 JS 的 undefined 与「非 undefined」。
                # ``onPrompt`` 的契约是 ``=> void``（standard-interaction.ts:59,67）：Python 的
                # void 回调自然返回 ``None``，即 JS 的 undefined —— ``None`` 不触发本分支
                #（Controller r2c 裁定；JS 侧显式返回 null 的路径在 Python 不可达，见 README）。
                _observe_rejection_only(returned)
                raise InteractionError("INTERACTION_ASYNC_NOTIFICATION")
            pending.notifying = False
            if self._abort_controller.signal.aborted:
                finish(_stop("REJECT", "CANCELLED"))
            elif pending.captured is not None:
                finish(_ok(pending.captured))
            elif self._attachment is not None:
                pending.published = True
                self._attachment.waiting(True)
        except Exception:
            finish(_stop("FAILED", "INTERACTION_NOTIFICATION_FAILED"))
        result = await future
        # TS ``#wait`` 返回已结算值后再入一次微任务队列，#resolve 的续延才继续。
        await asyncio.sleep(0)
        return result

    # -- 失效与事件（SI:127-134）----------------------------------------------

    def _invalidate(self, keys: Any = UNDEFINED) -> None:
        """TS ``#invalidate(keys?)``（SI:127-130）：``keys === undefined`` 表示全部。

        显式 ``null`` 是调用方提供的值：``null.includes`` 抛 ``TypeError``，由 ``#resolve``
        的外层 ``catch`` 接住映射为 ``INTERACTION_DECISION_FAILED``（SI:196）。
        """
        updated: list[dict[str, Any]] = []
        for record in self._records:
            if record["valid"] and (is_undefined(keys) or record["response"]["decisionKey"] in keys):
                updated.append({"response": record["response"], "valid": False})
            else:
                updated.append(record)
        self._records = updated

    def _event(self, response: Any = None) -> Any:
        """TS ``#event``：冻结的记录副本 + 可选响应（``standard-interaction.ts:131-134``）。"""
        records = tuple(self._records)
        if response is not None:
            return {"kind": "response", "response": response, "records": records}
        return {"kind": "initial", "records": records}

    # -- #resolve（SI:135-198）-------------------------------------------------

    async def _root_invoke_outcome(self, root: Any, action: Any) -> Outcome:
        """TS ``await root.invokeOutcome(...)``：等待结果并再入一次微任务队列。"""
        result = await root.invoke_outcome(action)
        await asyncio.sleep(0)
        return result

    async def _resolve(self, root: Any, initial: Any, decide: Any) -> Outcome:
        """TS ``#resolve``：分析循环；失败保留最小输入并按统一规则处理。"""
        if self._phase != "running":
            return _stop("FAILED", "INTERACTION_NOT_RUNNING")
        if self._abort_controller.signal.aborted:
            return _stop("REJECT", "CANCELLED")
        if self._resolving:
            return _stop("FAILED", "INTERACTION_RESOLVE_ACTIVE")
        self._resolving = True
        try:
            state: Any = initial
            event: Any = self._event()
            occurrence: Any = None
            while True:
                if self._abort_controller.signal.aborted:
                    return _stop("REJECT", "CANCELLED")

                def invoke_action() -> Any:
                    nonlocal occurrence
                    if self._abort_controller.signal.aborted:
                        return _stop("REJECT", "CANCELLED")
                    bound = occurrence
                    occurrence = None
                    if bound is not None:
                        mapped = map_clarification_response(bound["prepared"], bound["prompt"], event)
                        if mapped["status"] == "failed" or event["kind"] != "response":
                            return _stop("FAILED", "INTERACTION_CLARIFICATION_BINDING_FAILED")
                        delivered: Any = {**event, "clarification": mapped}
                        return decide(state, delivered, root, self._abort_controller.signal)
                    return decide(state, event, root, self._abort_controller.signal)

                result = await root.invoke_outcome(invoke_action)
                if self._abort_controller.signal.aborted:
                    return _stop("REJECT", "CANCELLED")
                if result["status"] != "COMPLETE":
                    return result
                decision = result["value"]
                invalidate = _get(decision, "invalidate")
                if not is_undefined(invalidate):
                    self._invalidate(invalidate)
                if decision["kind"] == "ready":
                    return _ok(decision["intent"])
                state = decision["state"]
                try:
                    has_prompt = "prompt" in decision
                    has_clarification = "clarification" in decision
                    if has_prompt == has_clarification:
                        raise InteractionError("INTERACTION_INVALID_PROMPT")
                    if has_clarification:
                        chosen = decision["clarification"]
                        if chosen is None or is_undefined(chosen):
                            raise InteractionError("INTERACTION_INVALID_PROMPT")
                        prepared = ClarificationElement._read_binding(chosen)
                        self._revision += 1
                        prompt = make_prompt(prepared["prompt"], self._id, self._revision)
                        occurrence = {"prepared": prepared, "prompt": prompt}
                    else:
                        chosen = decision["prompt"]
                        if chosen is None or is_undefined(chosen):
                            raise InteractionError("INTERACTION_INVALID_PROMPT")
                        self._revision += 1
                        prompt = make_prompt(chosen, self._id, self._revision)
                except Exception:
                    return _stop("FAILED", "INTERACTION_INVALID_PROMPT")
                if self._abort_controller.signal.aborted:
                    return _stop("REJECT", "CANCELLED")
                response = await root.invoke_outcome(lambda: self._wait(prompt))
                if response["status"] != "COMPLETE":
                    return response
                if self._abort_controller.signal.aborted:
                    return _stop("REJECT", "CANCELLED")
                accepted = response["value"]
                if accepted["action"] == "cancel":
                    self.cancel()
                    return _stop("REJECT", "CANCELLED")
                if accepted["action"] == "reject":
                    return _stop("REJECT", "INTERACTION_REJECTED")
                checkpoint = self._attachment.feedback() if self._attachment is not None else None
                if checkpoint is not None and checkpoint["status"] != "COMPLETE":
                    return checkpoint
                if accepted["action"] == "revise":
                    self._invalidate()
                else:
                    self._invalidate([accepted["decisionKey"]])
                self._records.append({"response": accepted, "valid": True})
                event = self._event(accepted)
        except Exception:
            return _stop("FAILED", "INTERACTION_DECISION_FAILED")
        finally:
            self._resolving = False

    # -- #track / #runScope（SI:199-223）---------------------------------------

    def _track(self, operation: Any) -> Any:
        """TS ``#track``：登记在途操作，结算后移除。"""
        self._active.add(operation)

        def _release(done: Any) -> None:
            self._active.discard(operation)

        operation.add_done_callback(_release)
        return operation

    async def _run_scope(self, root: Any, work: Any) -> Outcome:
        scope = _InteractionScope(self, root)
        try:
            result = await _await(work(scope))
            if len(self._active) > 0:
                return {"status": "UNKNOWN", "reason": {"code": "INTERACTION_UNJOINED_WORK", "message": _UNJOINED_MESSAGE}}
            return result
        finally:
            if len(self._active) > 0:
                self.cancel()
                if self._active:
                    await asyncio.gather(*list(self._active), return_exceptions=True)

    # -- #execute / run / runIn（SI:225-258）------------------------------------

    async def _execute(self, action: Any) -> Outcome:
        if self._phase != "new":
            return _stop("FAILED", "INTERACTION_ALREADY_RUN")
        self._phase = "running"
        try:
            if self._abort_controller.signal.aborted:
                return _stop("REJECT", "CANCELLED")
            return await _await(action())
        finally:
            self._phase = "terminal"
            self._pending = None

    async def run(self, limits: Any, work: Any) -> Outcome:
        """只能执行一次；``StandardWorkflowSession(limits).run(root => #runScope(root, work))``。"""
        return await self._execute(
            lambda: StandardWorkflowSession(limits).run(lambda root: self._run_scope(root, work))
        )

    async def run_in(self, root: Any, work: Any) -> Outcome:
        """附着已有受控 Workflow；共享根额度、作用域及取消，不创建 Session（``SI:238-258``）。"""
        async def borrowed(child: Any, attachment: Any) -> Outcome:
            self._attachment = attachment

            def child_aborted() -> None:
                self.cancel()

            def self_aborted() -> None:
                attachment.cancel()

            child.signal.add_event_listener("abort", child_aborted, once=True)
            self._abort_controller.signal.add_event_listener("abort", self_aborted, once=True)
            try:
                if child.signal.aborted:
                    self.cancel()
                if self._abort_controller.signal.aborted:
                    self_aborted()
                    return _stop("REJECT", "CANCELLED")
                result = await self._run_scope(child, work)
                if self._abort_controller.signal.aborted and result["status"] == "COMPLETE":
                    return _stop("REJECT", "CANCELLED")
                return result
            finally:
                child.signal.remove_event_listener("abort", child_aborted)
                self._abort_controller.signal.remove_event_listener("abort", self_aborted)
                self._attachment = None

        return await self._execute(lambda: borrow_interaction_scope(root, borrowed))
