"""``kernel-lifecycle.ts`` 的 Python 原生 asyncio 移植（``KernelLifecycle``）。"""

from __future__ import annotations

import asyncio
import inspect
import re
import sys
import weakref
from collections.abc import Callable, Coroutine, Iterable, Mapping
from typing import Any, Generic, Self

from domain_harness.base import UNDEFINED
from domain_harness.base._sentinel import is_undefined

from ._types import ContextT, LifecycleLogRecord, LifecycleLogger, StaticCorePackage

_ID_RE = re.compile(r"[a-zA-Z0-9._-]{1,100}")
START_ONCE_MESSAGE = "Domain App lifecycle can only start once"
CLOSING_MESSAGE = "The Domain App lifecycle is closing"
INIT_LOG_MESSAGE = "A Core Init raised an unhandled error"
INIT_NOT_CONSTRUCTOR_MESSAGE = "core.Init is not a constructor"
BUSINESS_LOG_MESSAGE = "An unhandled business execution error reached KDP"
EXIT_LOG_MESSAGE = "An Exit Hook failed; continuing cleanup"


class LifecycleClosingError(Exception):
    """对应 TS 模块内 ``LifecycleClosingError``（``kernel-lifecycle.ts:85-90``），不是 API.tsv 根导出。"""

    __slots__ = ()
    name = "LifecycleClosingError"

    def __init__(self) -> None:
        super().__init__(CLOSING_MESSAGE)


class _StartOnceError(Exception):
    """对应 TS ``new Error('Domain App lifecycle can only start once')``：``name='Error'`` 且无额外自有字段。"""

    __slots__ = ()
    name = "Error"

    def __init__(self) -> None:
        super().__init__(START_ONCE_MESSAGE)


class _ConsoleLogger:
    """``logger`` 缺省值（对应 TS ``console`` 的 ``error`` 方法）。"""

    def error(self, record: LifecycleLogRecord) -> None:
        sys.stderr.write(f"{dict(record)!r}\n")


def _ignore_error(_error: BaseException) -> None:
    """显式丢弃已捕获异常（对应 TS ``then(() => undefined, () => undefined)`` 或空 ``catch`` 分支）。"""
    return None


def _consume_future(fut: asyncio.Future) -> None:
    """标记 Future/Task 的异常已被取走，避免事件循环报告未检索异常；不改变 ``await`` 的抛出行为。"""
    if not fut.cancelled():
        _ignore_error(fut.exception())


def _to_exception(typ: Any, val: Any) -> BaseException:
    if isinstance(typ, BaseException):
        return typ
    if isinstance(val, BaseException):
        return val
    if val is None:
        return typ()
    return typ(val)


class _Flight(Coroutine):
    """围绕单个共享 Task/Future 的可重复 awaitable（行为对齐 JS Promise）。

    - 同时实现 ``Coroutine`` ABC，故可直接传给 ``asyncio.run``、``asyncio.create_task``、``asyncio.gather``；
    - 同一 ``_Flight`` 可被多个等待者并发/重复 ``await``，全部拿到同一结果/同一异常原对象；
    - 共享 Task/Future 未收敛时，每个等待者（每次 ``await`` 迭代或每个 ``send``/``throw`` 驱动 Task）
      挂在自己的私有代理 Future 上；共享对象收敛后由 ``_mirror`` 把结果/异常**单向**搬运给所有仍存活的
      代理。因此某个等待者被取消（``Task.cancel()`` / ``asyncio.wait_for`` 超时）只取消自己的代理，
      绝不取消或打断底层共享 Task（对齐 JS Promise 无取消语义）；
    - 通过 ``send``/``throw`` 包装时按当前驱动 Task 隔离迭代器，多个外层 Task 共享同一 ``_Flight`` 互不串扰。
    """

    def __init__(self, target: asyncio.Future | Callable[[], Any]) -> None:
        if isinstance(target, asyncio.Future):
            self._fut: asyncio.Future | None = target
            self._factory: Callable[[], Any] | None = None
            target.add_done_callback(_consume_future)
        else:
            self._fut = None
            self._factory = target
        self._iters: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
        self._root_iter: Any = None

    def _ensure(self) -> asyncio.Future:
        fut = self._fut
        if fut is None:
            factory = self._factory
            assert factory is not None
            res = factory()
            self._factory = None
            if isinstance(res, asyncio.Future):
                fut = res
            else:
                try:
                    fut = asyncio.get_running_loop().create_task(res)
                except BaseException:
                    if inspect.iscoroutine(res):
                        res.close()
                    raise
            fut.add_done_callback(_consume_future)
            self._fut = fut
        return fut

    def __await__(self) -> Any:
        fut = self._ensure()
        if fut.done():
            # 已收敛：不经过挂起直接取值/抛错（已 settled 的 Promise 同步取值）。
            return fut.result()
        # 未收敛：本等待者挂在自己的私有代理 Future 上。等待者被取消只取消自己的代理，
        # 不会触达共享 Task；共享 Task 收敛后由 _mirror 单向搬运结果/异常到所有仍存活的代理。
        proxy: asyncio.Future = fut.get_loop().create_future()
        proxy.add_done_callback(_consume_future)

        def _mirror(src: asyncio.Future) -> None:
            if proxy.done():
                return
            if src.cancelled():
                proxy.cancel()
            elif src.exception() is not None:
                proxy.set_exception(src.exception())
            else:
                proxy.set_result(src.result())

        fut.add_done_callback(_mirror)
        try:
            # 走 Future.__await__ 的 yield-from 协议挂起到代理（等待者取消只取消代理）。
            result = yield from proxy.__await__()
        except BaseException:
            fut.remove_done_callback(_mirror)
            raise
        return result

    def _get_iter(self) -> tuple[Any, Any]:
        cur = asyncio.current_task()
        if cur is None:
            if self._root_iter is None:
                self._root_iter = self.__await__()
            return self._root_iter, None
        it = self._iters.get(cur)
        if it is None:
            it = self.__await__()
            self._iters[cur] = it
        return it, cur

    def _drop_iter(self, cur: Any) -> None:
        if cur is None:
            self._root_iter = None
        else:
            self._iters.pop(cur, None)

    def send(self, value: Any) -> Any:
        it, cur = self._get_iter()
        try:
            return it.send(value)
        except BaseException:
            self._drop_iter(cur)
            raise

    def throw(self, typ: Any, val: Any = None, tb: Any = None) -> Any:
        it, cur = self._get_iter()
        try:
            exc = _to_exception(typ, val)
            if tb is not None:
                exc = exc.with_traceback(tb)
            return it.throw(exc)
        except BaseException:
            self._drop_iter(cur)
            raise

    def close(self) -> None:
        cur = asyncio.current_task()
        if cur is not None and cur in self._iters:
            it = self._iters.pop(cur)
        else:
            it = self._root_iter
            self._root_iter = None
        if it is not None:
            it.close()


def _rejected(error: Exception) -> _Flight:
    def make_failed() -> asyncio.Future:
        fut = asyncio.get_running_loop().create_future()
        fut.set_exception(error)
        return fut

    return _Flight(make_failed)


def _start_on_loop(coro_fn: Callable[[], Coroutine[Any, Any, Any]]) -> _Flight:
    """有运行中事件循环时立即调度 Task（对齐微任务立即入队），否则延迟到首次 await 时绑定循环。"""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return _Flight(coro_fn)
    return _Flight(loop.create_task(coro_fn()))


async def _await_none(aw: Coroutine[Any, Any, Any] | Any) -> None:
    await aw


async def _await_value(aw: Any) -> Any:
    return await aw


async def _raise_saved(error: Exception) -> Any:
    raise error


async def _drain_log(aw: Any) -> None:
    try:
        await aw
    except Exception as error:
        _ignore_error(error)


def _field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj[name] if name in obj else default
    return getattr(obj, name, default)


def _package_meta(core: Any) -> Any:
    return _field(core, "packageMeta")


def _core_order(core: Any) -> Any:
    return _field(_package_meta(core), "order")


def _core_factory(core: Any) -> Any:
    """读取零参 Init 工厂；兼容 ``Init`` 键/属性与 ``init_factory`` 键/属性别名。

    HYG2 字段级口径：``core.Init === undefined``（TS kernel-lifecycle.ts:142）只豁免**缺失/
    undefined**；显式 null（None）原样返回，由调用点按 TS ``new core.Init()`` 的失败形态抛
    ``TypeError: core.Init is not a constructor``。``init_factory`` 别名仅在 Init 缺失时生效；
    别名为 None 视作未提供（Python 特有扩展的既有口径，键缺失行为不变）。
    """
    factory = _field(core, "Init", UNDEFINED)
    if is_undefined(factory):
        alias = _field(core, "init_factory", None)
        if alias is not None and not is_undefined(alias):
            return alias
        return UNDEFINED
    return factory


class _Entered:
    __slots__ = ("element", "cid", "index")

    def __init__(self, element: Any, cid: str, index: int) -> None:
        self.element = element
        self.cid = cid
        self.index = index


class KernelLifecycle(Generic[ContextT]):
    """最小 KDP 生命周期（``kernel-lifecycle.ts:100``）：静态 Order 进入、真实栈逆序 Exit、共享关闭屏障。

    方法返回 ``Coroutine`` 兼容的 awaitable，可在异步代码中直接 ``await``，也可传给 ``asyncio.run``。
    阶段内部依次为 ``created -> starting -> running -> stopping -> stopped``；``aclose()`` 在调用时同步
    把阶段置为 ``stopping`` 并复用同一共享退出 awaitable，异步上下文管理器退出时自动 ``await aclose()``。
    """

    def __init__(
        self,
        cores: Iterable[StaticCorePackage],
        logger: Any = UNDEFINED,
    ) -> None:
        self._cores = cores
        # TS 参数默认值 `logger: LifecycleLogger = console`（kernel-lifecycle.ts:110）只替换
        # undefined：显式 null 保留为 null 记录器，``log()`` 里的属性读取抛错被 :285-290 的
        # try/catch 吞掉 → 全程静默（HYG2）。
        self._logger: Any = _ConsoleLogger() if is_undefined(logger) else logger
        self._entered: list[_Entered] = []
        self._pending: set[asyncio.Future] = set()
        self._business_flights: set[asyncio.Future] = set()
        self._phase = "created"
        self._init_flight: _Flight | None = None
        self._exit_flight: _Flight | None = None

    def start(self, context: ContextT) -> Coroutine[Any, Any, None]:
        """启动全部静态 Core（对齐 ``kernel-lifecycle.ts:114-132``）。"""
        if self._phase != "created":
            return _rejected(_StartOnceError())
        self._phase = "starting"
        init_flight = _start_on_loop(lambda: self._start_cores(context))
        self._init_flight = init_flight
        return _start_on_loop(lambda: self._start_guard(init_flight))

    async def _start_guard(self, init_flight: _Flight) -> None:
        try:
            await init_flight
        except Exception as error:
            if not isinstance(error, LifecycleClosingError):
                self._log({
                    "event": "DH_KDP_UNHANDLED",
                    "stage": "init",
                    "message": INIT_LOG_MESSAGE,
                })
            await self.aclose()
            raise error

    async def _start_cores(self, context: ContextT) -> None:
        init_context: dict[str, Any] = dict(context) if isinstance(context, Mapping) else dict(vars(context))
        init_context["enter"] = self._make_enter_callback(init_context)

        ordered = sorted(list(self._cores), key=_core_order)
        for core in ordered:
            self._ensure_starting()
            factory = _core_factory(core)
            # TS `if (core.Init === undefined) continue;`（kernel-lifecycle.ts:142）：只有缺失/
            # undefined 跳过（HYG2）；显式 null/原始值走 `new core.Init()` 失败形态。
            if is_undefined(factory):
                continue
            if factory is None or not callable(factory):
                raise TypeError(INIT_NOT_CONSTRUCTOR_MESSAGE)
            element = factory()
            package_id = _field(_package_meta(core), "id")
            await self._enter(element, init_context, package_id)
        self._ensure_starting()
        self._phase = "running"

    def _make_enter_callback(self, init_context: dict[str, Any]) -> Callable[..., Coroutine[Any, Any, None]]:
        def enter(element: Any, component_id: Any = None) -> Coroutine[Any, Any, None]:
            return self._enter(element, init_context, component_id)

        return enter

    def _ensure_starting(self) -> None:
        if self._phase != "starting":
            raise LifecycleClosingError()

    def _enter(self, element: Any, context: dict[str, Any], component_id: Any = None) -> _Flight:
        if self._phase != "starting":
            return _rejected(LifecycleClosingError())

        raw_id = component_id if (component_id is not None and not is_undefined(component_id)) else type(element).__name__
        cid = raw_id if (isinstance(raw_id, str) and _ID_RE.fullmatch(raw_id) is not None) else "unknown-component"
        self._entered.append(_Entered(element, cid, len(self._entered)))

        loop = asyncio.get_running_loop()
        try:
            start_fn = _field(element, "start")
            raw = start_fn(context)
        except Exception as error:
            fut = loop.create_task(_raise_saved(error))
        else:
            if inspect.isawaitable(raw):
                fut = loop.create_task(_await_none(raw))
            else:
                fut = loop.create_future()
                fut.set_result(None)
        self._pending.add(fut)
        fut.add_done_callback(self._on_pending_done)
        return _Flight(fut)

    def _on_pending_done(self, fut: asyncio.Future) -> None:
        self._pending.discard(fut)
        _consume_future(fut)

    def execute(self, business: Callable[[], Any]) -> Coroutine[Any, Any, Any]:
        """在 ``running`` 阶段执行一次业务体并透传其返回值/原异常（``kernel-lifecycle.ts:190-213``）。"""
        if self._phase != "running":
            return _rejected(LifecycleClosingError())

        loop = asyncio.get_running_loop()
        try:
            raw = business()
        except Exception as error:
            fut = loop.create_task(_raise_saved(error))
        else:
            if inspect.isawaitable(raw):
                fut = loop.create_task(_await_value(raw))
            else:
                fut = loop.create_future()
                fut.set_result(raw)
        self._business_flights.add(fut)
        fut.add_done_callback(self._on_business_done)
        return _Flight(loop.create_task(self._execute_guard(fut)))

    def _on_business_done(self, fut: asyncio.Future) -> None:
        self._business_flights.discard(fut)
        _consume_future(fut)

    async def _execute_guard(self, fut: asyncio.Future) -> Any:
        try:
            return await fut
        except Exception:
            self._log({
                "event": "DH_KDP_UNHANDLED",
                "stage": "business",
                "message": BUSINESS_LOG_MESSAGE,
            })
            raise

    def run(self, context: ContextT, business: Callable[[], Any]) -> Coroutine[Any, Any, Any]:
        """单轮便捷入口：``start`` -> ``execute`` -> ``finally aclose``（``kernel-lifecycle.ts:216-223``）。"""
        start_flight = self.start(context)
        return _start_on_loop(lambda: self._run_impl(start_flight, business))

    async def _run_impl(
        self,
        start_flight: Coroutine[Any, Any, None],
        business: Callable[[], Any],
    ) -> Any:
        await start_flight
        try:
            return await self.execute(business)
        finally:
            await self.aclose()

    def aclose(self) -> Coroutine[Any, Any, None]:
        """关闭屏障（对应 ``[Symbol.asyncDispose]``）：同步置 ``stopping``，共享同一退出 awaitable。"""
        if self._exit_flight is not None:
            return self._exit_flight
        self._phase = "stopping"
        flight = _start_on_loop(self._close_entered)
        self._exit_flight = flight
        return flight

    async def _close_entered(self) -> None:
        try:
            if self._init_flight is not None:
                try:
                    await self._init_flight
                except Exception as error:
                    _ignore_error(error)
            while self._pending:
                await asyncio.wait(tuple(self._pending))
            while self._business_flights:
                await asyncio.wait(tuple(self._business_flights))

            disposed: set[int] = set()
            for record in reversed(self._entered):
                key = id(record.element)
                if key in disposed:
                    continue
                disposed.add(key)
                try:
                    hook = _field(record.element, "aclose", None)
                    if hook is None or is_undefined(hook):
                        continue
                    returned = hook()
                    if inspect.isawaitable(returned):
                        await returned
                except Exception:
                    self._log({
                        "event": "DH_KDP_EXIT_FAILED",
                        "stage": "exit",
                        "message": EXIT_LOG_MESSAGE,
                        "componentId": record.cid,
                        "entryIndex": record.index,
                        "reasonCode": "EXIT_HOOK_FAILED",
                    })
            self._entered.clear()
        finally:
            self._phase = "stopped"

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.aclose()

    def _log(self, record: LifecycleLogRecord) -> None:
        try:
            returned = self._logger.error(record)
        except Exception as error:
            _ignore_error(error)
            return
        if not inspect.isawaitable(returned):
            return
        if isinstance(returned, asyncio.Future):
            returned.add_done_callback(_consume_future)
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError as error:
            _ignore_error(error)
            if inspect.iscoroutine(returned):
                returned.close()
            return
        try:
            task = loop.create_task(_drain_log(returned))
            task.add_done_callback(_consume_future)
        except Exception as error:
            _ignore_error(error)
            if inspect.iscoroutine(returned):
                returned.close()
