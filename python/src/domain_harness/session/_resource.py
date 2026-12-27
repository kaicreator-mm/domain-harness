"""内部 Workflow 资源原语与根时钟（移植 workflow-resource-control.ts，非根导出）。

同一根账本原子接纳所有维度；业务回调和作用域生命周期由原生 Workflow 持有。
Python 侧 ``WorkflowClock`` 提供仅关键字的内部注入点 ``now=``（缺省为单调毫秒时钟，
行为与缺省时完全一致）。这是 Python 特有的测试接缝（TS ``WorkflowClock`` 硬编码
``performance.now()``，无注入点），不是公共合同的一部分，也不进入根导出。
"""
from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass
from typing import Any, Callable
from weakref import WeakKeyDictionary, WeakSet

from domain_harness.base import UNDEFINED, is_safe_integer
from domain_harness.base._numbers import js_number_to_string
from domain_harness.base._sentinel import is_undefined

__all__ = [
    "EVENT_SCAN_WORK",
    "Admission",
    "SessionAbortController",
    "SessionAbortSignal",
    "LocalWorkQuota",
    "ResourceCharge",
    "ResourceTicket",
    "WorkflowClock",
    "WorkflowResourceLedger",
    "frame_scan_work",
    "install_admission_boundary",
    "knowledge_scan_work",
    "lease_scan_work",
]

EVENT_SCAN_WORK = math.ceil(65536 / 256) + 4 * 8192  # 33024
MAX_LIMIT = 2**31 - 1

#: ResourceFailure 全集（workflow-resource-control.ts:5-9）。
RESOURCE_FAILURES = (
    "WORKFLOW_INVALID_LIMIT",
    "WORKFLOW_CALL_BUDGET",
    "WORKFLOW_STEP_BUDGET",
    "WORKFLOW_WORK_BUDGET",
    "WORKFLOW_EVENT_BUDGET",
    "WORKFLOW_ACTIVE_SCOPE_LIMIT",
    "WORKFLOW_MODEL_CALL_BUDGET",
    "WORKFLOW_MODEL_RETRY_BUDGET",
    "WORKFLOW_MODEL_TOKEN_BUDGET",
    "WORKFLOW_LOCAL_WORK_BUDGET",
    "WORKFLOW_DURABLE_ADMISSION",
)

ResourceFailure = str

#: 接纳结果：``{ok: True, ticket}`` 或 ``{ok: False, code}``。
Admission = dict

#: 资源申请（未给出的维度按 0；workflow-resource-control.ts:20-31）。
ResourceCharge = dict


def valid(n: Any, max_value: int = 2**53 - 1) -> bool:
    """TS ``valid``：``Number.isSafeInteger(n) && n >= 0 && n <= max``。"""
    return is_safe_integer(n) and n >= 0 and n <= max_value


def js_display(value: Any) -> str:
    """V8 错误文案里的值渲染（``Cannot use 'in' operator …`` 等）：字符串原样、
    ``true``/``false``/``null``、数字走 ``Number::toString(10)``。"""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return js_number_to_string(value)
    return str(value)


def _model_reserved_ok(model_value: Any) -> bool:
    """TS ``!(model && 'maxReservedTokens' in model && model.maxReservedTokens !== undefined)``
    （workflow-resource-control.ts:165；HYG2 字段级 null 口径）。

    JS falsy（缺失/None/``''``/0/False）短路放行；dict 按键存在且「非 undefined」判定；
    **truthy 原始值**（非空串/非零数/True）在 TS 里 ``'x' in model`` 直接抛
    ``TypeError: Cannot use 'in' operator to search for 'maxReservedTokens' in x``，此处同位
    同文案复刻；list 按 JS ``in`` 的**属性查找**语义——命中的只有下标（``"0"``/``"1"``…）
    与自定义属性，字符串键 ``"maxReservedTokens"`` 不是下标、Python list 亦无自定义属性，
    故恒查不到 → 放行（Node 实测 M1/M2：含该元素的数组 admitted；M5：带自定义属性的
    数组命中 → invalid；RV-HYG2-3：旧实现用元素相等判定，含该元素的数组被误拒）。
    """
    if model_value is None or is_undefined(model_value):
        return True
    if not model_value:
        return True
    if isinstance(model_value, dict):
        return not ("maxReservedTokens" in model_value and not is_undefined(model_value["maxReservedTokens"]))
    if isinstance(model_value, (str, int, float)):
        raise TypeError(
            f"Cannot use 'in' operator to search for 'maxReservedTokens' in {js_display(model_value)}"
        )
    # list（及一切「可迭代但非 dict」形态）：JS ``in`` 是属性查找，字符串键不可能命中下标。
    return True


def frame_scan_work(max_items: int) -> int:
    """固定帧扫描计费（workflow-resource-control.ts:106-109）；越界抛 ``RangeError``。"""
    if not valid(max_items, 4096):
        raise ValueError("Invalid frame scan bound")
    return 1 + 4 * max_items


def knowledge_scan_work(max_items: int) -> int:
    """固定知识扫描计费（workflow-resource-control.ts:111-114）；越界抛 ``RangeError``。"""
    if not valid(max_items, 4096):
        raise ValueError("Invalid knowledge scan bound")
    return 1 + 16 * max_items


def lease_scan_work(max_bindings: int) -> int:
    """固定租约扫描计费（workflow-resource-control.ts:116-119）；越界抛 ``RangeError``。"""
    if not valid(max_bindings, 2048):
        raise ValueError("Invalid lease scan bound")
    return 1 + 4 * max_bindings


@dataclass(frozen=True, eq=False)
class LocalWorkQuota:
    """局部预算配额对象：按对象身份登记在账本上（TS 冻结对象 ``{kind}``）。

    eq=False 保持对象身份哈希：TS WeakMap 按身份键控，若用默认值相等语义，
    所有配额在 Python WeakKeyDictionary 里会塌缩成同一键并使父链自引用。
    """

    kind: str = "workflow-local-work"


@dataclass
class _LocalBalance:
    parent: "LocalWorkQuota | None"
    remaining: int


#: 内部原生账本接线：持久提交先于内存扣账及票据签发（workflow-resource-control.ts:122）。
AdmissionBoundary = Callable[[dict, "LocalWorkQuota | None"], Any]

_admission_boundaries: "WeakKeyDictionary[WorkflowResourceLedger, AdmissionBoundary]" = WeakKeyDictionary()
_used_ledgers: "WeakSet[WorkflowResourceLedger]" = WeakSet()
_admitting_ledgers: "WeakSet[WorkflowResourceLedger]" = WeakSet()


def install_admission_boundary(ledger: "WorkflowResourceLedger", boundary: AdmissionBoundary) -> None:
    """安装持久接纳边界（workflow-resource-control.ts:126-129）；已使用或已安装即抛 ``Error``。"""
    if ledger in _used_ledgers or ledger in _admission_boundaries:
        raise RuntimeError("WORKFLOW_DURABLE_ADMISSION")
    _admission_boundaries[ledger] = boundary


class ResourceTicket:
    """已扣除额度的票据只允许原拥有者按对象身份使用（workflow-resource-control.ts:46-97）。"""

    def __init__(
        self,
        owner: Any,
        events: int,
        terminal_reads: int,
        active_scopes: int,
        release_active: Callable[[int], None],
        settle: Callable[[], bool] | None = None,
    ) -> None:
        self._owner = owner
        self._events = events
        self._terminal_reads = terminal_reads
        self._active_scopes = active_scopes
        self._closed = False
        self._release_active = release_active
        self._settle = settle

    def event(self, owner: Any) -> bool:
        if owner is not self._owner or self._closed or self._events == 0:
            return False
        self._events -= 1
        return True

    def terminal_read(self, owner: Any) -> bool:
        if owner is not self._owner or self._closed or self._terminal_reads == 0:
            return False
        self._terminal_reads -= 1
        return True

    def split_child(self, owner: Any, child_owner: Any) -> "ResourceTicket | None":
        """将已原子接纳的子作用域记录和活动占位移交给唯一子所有者，不重复扣账。"""
        if (
            self._settle is not None
            or owner is not self._owner
            or self._closed
            or self._events < 3
            or self._active_scopes < 2
        ):
            return None
        self._events -= 3
        self._active_scopes -= 1
        return ResourceTicket(child_owner, 3, 0, 1, self._release_active)

    def close(self, owner: Any) -> bool:
        """只能由拥有者在本地操作实际结算、作用域关闭后调用；只一次。"""
        if owner is not self._owner or self._closed:
            return False
        self._closed = True
        self._events = 0
        self._terminal_reads = 0
        # 持久结算失败时票据不再可用，但不能虚报活动占位已释放。
        if self._settle is not None:
            try:
                if not self._settle():
                    return False
            except Exception:
                return False
        self._release_active(self._active_scopes)
        self._active_scopes = 0
        return True


def _denied(code: ResourceFailure) -> Admission:
    return {"ok": False, "code": code}


class WorkflowResourceLedger:
    """兼容旧 calls/steps；managed 配额按冻结合同扩展同一个账本（:135-266）。

    构造函数不抛错；非法账本之后所有 ``reserve`` 一律 ``WORKFLOW_INVALID_LIMIT``。
    所有祖先局部 work 余额与根余额同步检查后才统一扣除——父子竞争最后一份预算时只有一方成功。
    """

    def __init__(self, calls: int, steps: int, limits: Any = UNDEFINED) -> None:
        self._calls = calls
        self._steps = steps
        managed = not is_undefined(limits)
        self._managed = managed
        # TS `limits?.x ?? 0`（resource-control.ts:154-157）：缺失（undefined）与显式 null 都归 0
        # （RV2-W02-3）；limits 本身为 null 时 managed 仍为真、各维度归零。
        limit_map = limits if managed and isinstance(limits, dict) else None

        def _opt_zero(value: Any) -> Any:
            return 0 if value is None or is_undefined(value) else value

        self._work = _opt_zero(limit_map.get("maxWork")) if limit_map is not None else 0
        self._events = _opt_zero(limit_map.get("maxEvents")) if limit_map is not None else 0
        self._active_scopes = _opt_zero(limit_map.get("maxActiveScopes")) if limit_map is not None else 0
        model = limit_map.get("model") if limit_map is not None else None
        # TS `limits?.model?.x`：model 为 null/非对象与缺失同样走 `?? 0`；maxOutputTokens 无 `??`，
        # 缺失保持 undefined、显式 null 原样保留并令账本非法（resource-control.ts:157/:164）。
        model_map = model if isinstance(model, dict) else None
        self._model_calls = _opt_zero(model_map.get("maxCalls")) if model_map is not None else 0
        self._model_retries = _opt_zero(model_map.get("maxRetries")) if model_map is not None else 0
        self._output_limit = UNDEFINED if model_map is None else model_map.get("maxOutputTokens", UNDEFINED)
        self._valid = bool(
            valid(calls, MAX_LIMIT if managed else 2**53 - 1)
            and valid(steps, MAX_LIMIT if managed else 2**53 - 1)
            and valid(self._work, MAX_LIMIT)
            and valid(self._events, 65536)
            and valid(self._active_scopes, 4096)
            and valid(self._model_calls, MAX_LIMIT)
            and valid(self._model_retries, MAX_LIMIT)
        and (is_undefined(self._output_limit) or valid(self._output_limit, MAX_LIMIT))
        # TS `!(model && 'maxReservedTokens' in model && model.maxReservedTokens !== undefined)`
        # （resource-control.ts:165）：null/缺失短路；truthy 原始值抛 V8 同文案 TypeError（HYG2）。
        and _model_reserved_ok(model)
    )
        self._locals: "WeakKeyDictionary[LocalWorkQuota, _LocalBalance]" = WeakKeyDictionary()

    def remaining(self) -> dict:
        return {
            "calls": self._calls,
            "steps": self._steps,
            "work": self._work,
            "events": self._events,
            "activeScopes": self._active_scopes,
            "modelCalls": self._model_calls,
            "modelRetries": self._model_retries,
        }

    def local(self, max_work: int, parent: LocalWorkQuota | None = None) -> LocalWorkQuota:
        """局部预算只能在同一根账本创建；上限不会扩大根或祖先额度（:177-185）。"""
        if not self._managed or not self._valid or not valid(max_work, MAX_LIMIT) or (
            parent is not None and parent not in self._locals
        ):
            raise ValueError("Invalid local work quota")
        quota = LocalWorkQuota()
        self._locals[quota] = _LocalBalance(parent=parent, remaining=max_work)
        return quota

    def prepaid_local(self, max_work: int, entry_work: int, parent: LocalWorkQuota | None = None) -> LocalWorkQuota:
        """已由祖先预付的子入口只扣新建局部余额，不能再次扣根或祖先（:188-193）。"""
        if not valid(entry_work, MAX_LIMIT) or entry_work > max_work:
            raise ValueError("Invalid prepaid scope work")
        quota = self.local(max_work, parent)
        self._locals[quota].remaining -= entry_work
        return quota

    def local_remaining(self, quota: LocalWorkQuota) -> int:
        """根 ``work`` 与祖先链上各余额的最小值；外来配额抛 ``RangeError``（:195-205）。"""
        current: LocalWorkQuota | None = quota
        remaining = self._work
        while current is not None:
            balance = self._locals.get(current)
            if balance is None:
                raise ValueError("Foreign local work quota")
            remaining = min(remaining, balance.remaining)
            current = balance.parent
        return remaining

    def reserve(self, owner: Any, charge: ResourceCharge, local: LocalWorkQuota | None = None) -> Admission:
        """原子接纳：先完整验证，再同步扣除，失败不产生票据（:207-265）。"""
        _used_ledgers.add(self)
        if self in _admitting_ledgers:
            return _denied("WORKFLOW_DURABLE_ADMISSION")
        calls = charge.get("calls", 0)
        steps = charge.get("steps", 0)
        work = charge.get("work", 0)
        events = charge.get("events", 0)
        active_scopes = charge.get("activeScopes", 0)
        model_calls = charge.get("modelCalls", 0)
        model_retries = charge.get("modelRetries", 0)
        output_tokens = charge.get("outputTokens", 0)
        terminal_reads = charge.get("terminalReads", 0)
        managed_dimensions = (work, events, active_scopes, model_calls, model_retries, output_tokens, terminal_reads)
        if (
            not self._valid
            # TS `'reservedTokens' in charge && charge.reservedTokens !== undefined`（:216）：
            # 显式 null（None）也是「已提供的保留额」→ WORKFLOW_INVALID_LIMIT；只有缺失豁免（HYG2）。
            or ("reservedTokens" in charge and not is_undefined(charge["reservedTokens"]))
            or not valid(calls)
            or not valid(steps)
            or not all(valid(n) for n in managed_dimensions)
            or (not self._managed and (any(n != 0 for n in managed_dimensions) or local is not None))
            or terminal_reads > min(calls, steps, work)
            or model_retries > model_calls
            or (model_calls == 0 and output_tokens != 0)
            or (model_calls > 0 and (model_calls != 1 or output_tokens == 0))
        ):
            return _denied("WORKFLOW_INVALID_LIMIT")
        balances: list[_LocalBalance] = []
        current = local
        while current is not None:
            balance = self._locals.get(current)
            if balance is None:
                return _denied("WORKFLOW_INVALID_LIMIT")
            balances.append(balance)
            current = balance.parent
        if calls > self._calls:
            return _denied("WORKFLOW_CALL_BUDGET")
        if steps > self._steps:
            return _denied("WORKFLOW_STEP_BUDGET")
        if work > self._work:
            return _denied("WORKFLOW_WORK_BUDGET")
        if events > self._events:
            return _denied("WORKFLOW_EVENT_BUDGET")
        if active_scopes > self._active_scopes:
            return _denied("WORKFLOW_ACTIVE_SCOPE_LIMIT")
        if model_calls > self._model_calls:
            return _denied("WORKFLOW_MODEL_CALL_BUDGET")
        if model_retries > self._model_retries:
            return _denied("WORKFLOW_MODEL_RETRY_BUDGET")
        # TS `this.#outputLimit === undefined || outputTokens > this.#outputLimit`（resource-control.ts:238）。
        if model_calls > 0 and (is_undefined(self._output_limit) or output_tokens > self._output_limit):
            return _denied("WORKFLOW_MODEL_TOKEN_BUDGET")
        if any(work > balance.remaining for balance in balances):
            return _denied("WORKFLOW_LOCAL_WORK_BUDGET")

        boundary = _admission_boundaries.get(self)
        durable: Any = None
        if boundary is not None:
            _admitting_ledgers.add(self)
            try:
                durable = boundary(
                    {
                        "calls": calls,
                        "steps": steps,
                        "work": work,
                        "events": events,
                        "activeScopes": active_scopes,
                        "modelCalls": model_calls,
                        "modelRetries": model_retries,
                        "outputTokens": output_tokens,
                        "terminalReads": terminal_reads,
                    },
                    local,
                )
            except Exception:
                return _denied("WORKFLOW_DURABLE_ADMISSION")
            finally:
                _admitting_ledgers.discard(self)
            if not durable:
                return _denied("WORKFLOW_DURABLE_ADMISSION")

        self._calls -= calls
        self._steps -= steps
        self._work -= work
        self._events -= events
        self._active_scopes -= active_scopes
        self._model_calls -= model_calls
        self._model_retries -= model_retries
        for balance in balances:
            balance.remaining -= work
        ticket = ResourceTicket(
            owner,
            events,
            terminal_reads,
            active_scopes,
            lambda count: setattr(self, "_active_scopes", self._active_scopes + count),
            None if durable is None else durable["settle"],
        )
        return {"ok": True, "ticket": ticket}


#: ``ClockStop`` 原因字面量（workflow-resource-control.ts:268）。
ClockStop = str


def _perf_ms() -> float:
    return time.perf_counter() * 1000.0


class SessionAbortSignal:
    """``AbortSignal`` 等价物，额外保留 ``reason``（TS ``controller.abort(reason)``、
    ``signal.reason``；actor 协议只要求 aborted 与一次性监听，reason 是本模块语义所需）。"""

    def __init__(self) -> None:
        self._aborted = False
        self.reason: Any = None
        self._listeners: list[tuple[Any, bool]] = []

    @property
    def aborted(self) -> bool:
        return self._aborted

    def add_event_listener(self, event: str, listener: Any, *, once: bool = False) -> None:
        if any(existing is listener for existing, _ in self._listeners):
            return
        self._listeners.append((listener, bool(once)))

    def remove_event_listener(self, event: str, listener: Any) -> None:
        self._listeners = [(cb, once) for cb, once in self._listeners if cb is not listener]

    def _fire(self, reason: Any) -> None:
        if self._aborted:
            return
        self._aborted = True
        self.reason = reason
        for cb, once in list(self._listeners):
            if once:
                self.remove_event_listener("abort", cb)
            cb()


class SessionAbortController:
    """TS ``AbortController``：``abort(reason)`` 只触发一次并保留 reason。"""

    def __init__(self) -> None:
        self.signal = SessionAbortSignal()

    def abort(self, reason: Any = None) -> None:
        self.signal._fire(reason)


class WorkflowClock:
    """私有根时钟（workflow-resource-control.ts:275-381）。

    只有真实已发布的用户等待且无活动叶子时暂停 active；普通 IO 不暂停。
    定时器只关闭准入，绝不宣称资源已释放。``now`` 是仅关键字的内部注入点（Python 特有
    测试接缝，缺省为单调毫秒时钟）；有事件循环时按剩余额度安排 ``call_later`` 定时器，
    定时回调同样走 ``check()``，只关闭准入，不推定资源已释放。
    """

    def __init__(
        self,
        max_active_ms: Any,
        max_wall_ms: Any,
        max_settlement_ms: Any,
        external: Any = UNDEFINED,
        *,
        now: Callable[[], float] | None = None,
    ) -> None:
        self._now: Callable[[], float] = _perf_ms if now is None else now
        self._controller = SessionAbortController()
        self._started = self._now()
        self._last = self._started
        self._active = 0.0
        self._running = True
        self._finished = False
        self._reason: ClockStop | None = None
        self._timer: asyncio.TimerHandle | None = None
        self._settlement_start: float | None = None
        self._external = None if is_undefined(external) else external
        self._cancel = lambda: self.stop("cancelled")
        # TS `maxWallMs !== undefined && !valid(maxWallMs, MAX_LIMIT)`（resource-control.ts:293-294，
        # HYG2-A1）：只有 undefined（缺省）豁免；显式 null / 非法值一律 `Invalid workflow clock
        # limit`（Node 实测 W1/W4）；`maxActiveMs`/`maxSettlementMs` 缺键得 undefined 同拒（R3/R4）。
        if not valid(max_active_ms, MAX_LIMIT) or not valid(max_settlement_ms, MAX_LIMIT) or (
            not is_undefined(max_wall_ms) and not valid(max_wall_ms, MAX_LIMIT)
        ):
            raise ValueError("Invalid workflow clock limit")
        self._max_active_ms = max_active_ms
        self._max_wall_ms = None if is_undefined(max_wall_ms) else max_wall_ms
        self._max_settlement_ms = max_settlement_ms
        if self._external is not None and self._external.aborted:
            self.stop("cancelled")
        else:
            if self._external is not None:
                self._external.add_event_listener("abort", self._cancel, once=True)
            self.check()

    @property
    def signal(self) -> Any:
        return self._controller.signal

    @property
    def reason(self) -> ClockStop | None:
        return self._reason

    def _update(self) -> float:
        now = self._now()
        if self._running and not self._finished and self._reason is None:
            self._active += now - self._last
        self._last = now
        return now

    def _clear_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _schedule_timer(self, delay_ms: float) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return  # 无事件循环时不安排定时器；受控入口与 await 返回的同步 check 仍然覆盖截止
        self._timer = loop.call_later(max(1, math.ceil(delay_ms)) / 1000.0, self.check)

    def check(self) -> bool:
        """在每次受控入口及 await 返回时同步检查，覆盖定时器尚未被调度的情况（:319-331）。"""
        now = self._update()
        self._clear_timer()
        if self._finished or self._reason is not None:
            return False
        wall = float("inf") if self._max_wall_ms is None else self._max_wall_ms - (now - self._started)
        active = self._max_active_ms - self._active
        if wall <= 0:
            self.stop("wall-timeout")
            return False
        if active <= 0:
            self.stop("active-timeout")
            return False
        next_delay = min(wall, active if self._running else float("inf"))
        if math.isfinite(next_delay):
            self._schedule_timer(next_delay)
        return True

    def activity(self, active_leaves: int, published_waiting_leaves: int) -> bool:
        if not valid(active_leaves, 4096) or not valid(published_waiting_leaves, 4096):
            raise ValueError("Invalid workflow activity")
        if not self.check():
            return False
        self._running = active_leaves > 0 or published_waiting_leaves == 0
        return self.check()

    def remaining(self) -> dict:
        self.check()
        out = {"activeMs": max(0, self._max_active_ms - self._active)}
        if self._max_wall_ms is not None:
            out["wallMs"] = max(0, self._max_wall_ms - (self._last - self._started))
        return out

    def stop(self, reason: ClockStop) -> None:
        """只一次：累计、记录原因、开启结算窗口、清定时器、摘外部监听、触发内部取消（:352-360）。"""
        if self._finished or self._reason is not None:
            return
        self._update()
        self._reason = reason
        self.begin_settlement()
        self._clear_timer()
        if self._external is not None:
            self._external.remove_event_listener("abort", self._cancel)
        self._controller.abort(reason)

    def begin_settlement(self) -> int:
        """同一终止窗口不因后续读取或重试而重置（:363-366）。"""
        if self._settlement_start is None:
            self._settlement_start = self._now()
        return self.settlement_remaining()

    def settlement_remaining(self) -> int:
        if self._settlement_start is None:
            return self._max_settlement_ms
        return max(0, self._max_settlement_ms - (self._now() - self._settlement_start))

    def finish(self) -> None:
        """由根在实际本地资源结算后调用；不是取消或抢占（:374-380）。"""
        if self._finished:
            return
        self._update()
        self._finished = True
        self._clear_timer()
        if self._external is not None:
            self._external.remove_event_listener("abort", self._cancel)
