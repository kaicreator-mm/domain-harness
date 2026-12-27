"""Python mirror scripts for every ``lifecycle/*`` TS reference scenario.

Each script has signature ``async def run(ctx: Context, args: list) -> Any`` and uses the same
double roles (``log`` recording-log, ``fx`` effect-counter) as ``ts/scenarios.mjs``. Classes defined
inside ``run`` keep identical ``__name__`` to their TS counterparts so constructor-name fallback is
compared on the exact same string.
"""

from typing import Any

import asyncio

from domain_harness.base import UNDEFINED as BASE_UNDEFINED
from domain_harness.lifecycle import KernelLifecycle
from dh_oracle.tagged import UNDEFINED as ORACLE_UNDEFINED


class JsError(Exception):
    """Plain JS ``Error`` analogue: ``name == 'Error'`` and no extra own instance fields."""

    __slots__ = ()
    name = "Error"


def err_name(error: BaseException) -> str:
    name = getattr(error, "name", None)
    return name if isinstance(name, str) else type(error).__name__


class _Gate:
    def __init__(self) -> None:
        loop = asyncio.get_running_loop()
        self.promise = loop.create_future()

    def release(self) -> None:
        if not self.promise.done():
            self.promise.set_result(None)


def _trace(ctx: Any, label: str) -> None:
    ctx.doubles["log"].log("trace", label)


def _fx(ctx: Any, name: str) -> None:
    ctx.doubles["fx"].effect(name)


class _LogAdapter:
    def __init__(self, sink) -> None:
        self._sink = sink

    def error(self, record: dict) -> Any:
        return self._sink(record)


def _def_logger(ctx: Any) -> _LogAdapter:
    return _LogAdapter(lambda record: ctx.doubles["log"].log("log", record))


def _capture(awaitable: Any) -> Any:
    """Resolve to ``('return', value)`` or ``('throw', exc)`` (mirrors ``.then(ok, err)``)."""

    async def run() -> tuple[str, Any]:
        try:
            return ("return", await awaitable)
        except Exception as exc:
            return ("throw", exc)

    return asyncio.get_running_loop().create_task(run())


def make_core(core_id: str, order: Any, *, start: Any = None, exit: Any = None,
              ctor_error: Any = None, no_init: bool = False) -> dict[str, Any]:
    package_meta: dict[str, Any] = {"id": core_id, "role": "core", "order": order}
    if no_init:
        return {"packageMeta": package_meta}

    class Init:
        def __init__(self) -> None:
            if ctor_error is not None:
                raise ctor_error()

        def start(self, init_ctx: Any) -> Any:
            self._init_ctx = init_ctx
            return start(init_ctx) if start is not None else None

    if exit is not None:
        def _aclose(self: Any) -> Any:
            return exit()

        Init.aclose = _aclose  # type: ignore[attr-defined]
    return {"packageMeta": package_meta, "Init": Init}


def traced_core(dc: Any, core_id: str, order: Any, **opts: Any) -> dict[str, Any]:
    label = opts["label"] if opts.get("label") is not None else core_id
    meta_id = opts["metaId"] if opts.get("metaId") is not None else core_id

    def default_start(_init_ctx: Any) -> Any:
        _trace(dc, "start:" + label)
        _fx(dc, label + ":start")
        if opts.get("failInit"):
            msg = opts["initMessage"] if "initMessage" in opts else f"Init failure: {label}"
            raise JsError(msg)
        return None

    def default_exit() -> Any:
        _trace(dc, "exit:" + label)
        _fx(dc, label + ":exit")
        if opts.get("failExit"):
            msg = opts["exitMessage"] if "exitMessage" in opts else f"Exit failure: {label}"
            raise JsError(msg)
        return None

    start = opts.get("start") if opts.get("start") is not None else default_start
    exit_fn = None if opts.get("noExit") else (opts.get("exit") if opts.get("exit") is not None else default_exit)
    return make_core(meta_id, order, start=start, exit=exit_fn, ctor_error=opts.get("ctorError"),
                     no_init=opts.get("noInit", False))


def make_elem(label: str, *, start: Any = None, exit: Any = None) -> Any:
    class Elem:
        def start(self, init_ctx: Any) -> Any:
            if start is not None:
                return start(init_ctx)
            return None

    if exit is not None:
        def _aclose(self: Any) -> Any:
            return exit()

        Elem.aclose = _aclose  # type: ignore[attr-defined]
    return Elem()


async def s_order_skip_reverse_exit(ctx: Any, _args: list) -> Any:
    cores = [
        traced_core(ctx, "business", 6),
        traced_core(ctx, "no-init", 3, noInit=True),
        traced_core(ctx, "kdp", 0),
        traced_core(ctx, "sdk", 4, failExit=True, exitMessage="sensitive-sdk-exit-token"),
    ]
    kernel = KernelLifecycle(cores, _def_logger(ctx))

    def business() -> int:
        _trace(ctx, "business")
        _fx(ctx, "business:run")
        return 41

    result = await kernel.run({"appId": "reference-app"}, business)
    await kernel.aclose()
    return result


async def s_stable_order_ties(ctx: Any, _args: list) -> Any:
    cores = [traced_core(ctx, "b", 1), traced_core(ctx, "a", 1), traced_core(ctx, "z", 0)]
    kernel = KernelLifecycle(cores, _def_logger(ctx))
    await kernel.start({"appId": "ties"})
    value = await kernel.execute(lambda: {"total": 3, "label": "ok"})
    await kernel.aclose()
    return value


async def s_empty_cores(ctx: Any, _args: list) -> Any:
    kernel = KernelLifecycle([], _def_logger(ctx))
    return await kernel.run({"appId": "empty"}, lambda: 7)


async def s_no_init_only_cores(ctx: Any, _args: list) -> Any:
    cores = [traced_core(ctx, "c1", 1, noInit=True), traced_core(ctx, "c2", 0, noInit=True)]
    kernel = KernelLifecycle(cores, _def_logger(ctx))
    return await kernel.run({"appId": "no-init"}, lambda: "done")


async def s_context_spread_and_enter_fallback(ctx: Any, args: list) -> Any:
    context = args[0]

    class ExtensionInit:
        def start(self, _init_ctx: Any) -> None:
            _trace(ctx, "ext:start")
            _fx(ctx, "ExtensionInit:start")

        def aclose(self) -> None:
            _trace(ctx, "ext:exit")
            _fx(ctx, "ExtensionInit:exit")
            raise JsError("ext secret exit")

    async def parent_start(c: Any) -> None:
        ctx.doubles["log"].log("state", {
            "appId": c["appId"],
            "extra": c["extra"],
            "enterIsFunction": callable(c["enter"]),
        })
        await c["enter"](ExtensionInit())

    parent = make_core("parent", 0, start=parent_start, exit=lambda: (_trace(ctx, "parent:exit"), _fx(ctx, "parent:exit"), None)[2])
    parent["packageMeta"]["id"] = "parent-core"
    kernel = KernelLifecycle([parent], _def_logger(ctx))
    return await kernel.run(context, lambda: "ok")


async def s_component_id_sanitize(ctx: Any, _args: list) -> Any:
    ids = [
        "good.Name-1_x",
        "",
        "bad id/space",
        "x" * 101,
        "bad\n",
        "y" * 100,
        "中文-组件",
    ]

    def child(i: int) -> Any:
        return make_elem(
            "c" + str(i),
            start=lambda _ic: _trace(ctx, "child-start:" + str(i)),
            exit=lambda i=i: (_trace(ctx, "child-exit:" + str(i)), _fx(ctx, "child:exit:" + str(i)), _raise(JsError("child secret exit " + str(i))))[3],
        )

    children = [child(i) for i in range(len(ids))]

    async def parent_start(c: Any) -> None:
        for i in range(len(children)):
            await c["enter"](children[i], ids[i])

    parent = make_core("parent", 0, start=parent_start, exit=lambda: _trace(ctx, "parent:exit"))
    kernel = KernelLifecycle([parent], _def_logger(ctx))
    return await kernel.run({"appId": "sanitize"}, lambda: "done")


def _raise(exc: BaseException) -> Any:
    raise exc


async def s_three_packages_second_start_fails(ctx: Any, _args: list) -> Any:
    cores = [
        traced_core(ctx, "first", 1),
        traced_core(ctx, "second", 2, failInit=True, initMessage="SECRET_TOKEN_INIT_42"),
        traced_core(ctx, "third", 3),
    ]
    kernel = KernelLifecycle(cores, _def_logger(ctx))
    failure = None
    try:
        await kernel.start({"appId": "three"})
    except Exception as error:
        failure = error
    await kernel.aclose()
    raise failure


async def s_init_constructor_throws_unentered(ctx: Any, _args: list) -> Any:
    cores = [
        traced_core(ctx, "a", 1),
        traced_core(ctx, "b", 2, ctorError=lambda: JsError("ctor boom secret 999")),
        traced_core(ctx, "c", 3),
    ]
    kernel = KernelLifecycle(cores, _def_logger(ctx))
    return await kernel.start({"appId": "ctor-fail"})


async def s_init_async_reject_rich_error(ctx: Any, args: list) -> Any:
    root_error = args[0]
    b_start = _async_throw_after_tick(ctx, root_error)
    cores = [
        traced_core(ctx, "a", 0),
        traced_core(ctx, "b", 1, start=b_start),
    ]
    kernel = KernelLifecycle(cores, _def_logger(ctx))
    await kernel.start({"appId": "rich-err"})
    return "unreachable"


def _async_throw_after_tick(ctx: Any, root_error: BaseException):
    async def body() -> None:
        await asyncio.sleep(0)
        raise root_error

    def start(_ic: Any) -> Any:
        _trace(ctx, "start:b")
        _fx(ctx, "b:start")
        return body()

    return start


async def s_nested_child_enter_fails(ctx: Any, _args: list) -> Any:
    root = JsError("nested Init failed")

    class NestedChild:
        def start(self, _ic: Any) -> None:
            _trace(ctx, "child:init")
            raise root

        def aclose(self) -> None:
            _trace(ctx, "child:exit")

    class ParentInit:
        async def start(self, c: Any) -> None:
            _trace(ctx, "parent:init")
            await c["enter"](NestedChild())

        def aclose(self) -> None:
            _trace(ctx, "parent:exit")

    kernel = KernelLifecycle(
        [{"packageMeta": {"id": "kdp", "role": "core", "order": 0}, "Init": ParentInit}],
        _def_logger(ctx),
    )
    await kernel.start({"appId": "nested"})
    return "unreachable"


async def s_concurrent_close_during_start(ctx: Any, _args: list) -> Any:
    gate_a = _Gate()
    entered_b = _Gate()

    async def b_body() -> None:
        await gate_a.promise
        _trace(ctx, "finish:B")

    def b_start(_ic: Any) -> Any:
        _trace(ctx, "start:B")
        _fx(ctx, "B:start")
        entered_b.release()
        return b_body()

    cores = [traced_core(ctx, "A", 0), traced_core(ctx, "B", 1, start=b_start), traced_core(ctx, "C", 2)]
    kernel = KernelLifecycle(cores, _def_logger(ctx))

    async def start_ok() -> dict:
        try:
            await kernel.start({"appId": "conc"})
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "name": err_name(e), "message": str(e)}

    start_task = asyncio.get_running_loop().create_task(start_ok())
    await entered_b.promise
    close_flight = kernel.aclose()
    _trace(ctx, "aclose-called")
    gate_a.release()
    await close_flight
    return await start_task


async def s_concurrent_close_second_fails_l3(ctx: Any, _args: list) -> Any:
    root_cause = JsError("p2 root secret token")
    fail_gate = _Gate()
    entered_b = _Gate()
    logs: list[dict] = []

    async def p2_body() -> None:
        await fail_gate.promise
        raise root_cause

    def p2_start(_ic: Any) -> Any:
        _trace(ctx, "start:p2")
        _fx(ctx, "p2:start")
        entered_b.release()
        return p2_body()

    cores = [
        traced_core(ctx, "p1", 1),
        traced_core(ctx, "p2", 2, start=p2_start),
        traced_core(ctx, "p3", 3),
    ]
    logger = _LogAdapter(lambda r: (logs.append(r), _fx(ctx, "logger:" + r["event"]), None)[2])
    kernel = KernelLifecycle(cores, logger)
    start_p = _capture(kernel.start({"appId": "l3"}))
    await entered_b.promise
    close_p = kernel.aclose()
    _trace(ctx, "aclose-called")
    fail_gate.release()
    kind, s = await start_p
    await close_p
    await kernel.aclose()
    assert kind == "throw"
    return {
        "startSameRoot": s is root_cause,
        "startMessage": str(s),
        "logs": logs,
    }


async def s_close_during_suspended_init_blocks(ctx: Any, _args: list) -> Any:
    gate_p = _Gate()
    entered = _Gate()

    class SuspendedInit:
        async def start(self, _ic: Any) -> None:
            _trace(ctx, "A:start")
            _fx(ctx, "A:start")
            entered.release()
            await gate_p.promise
            _trace(ctx, "A:finish")

        def aclose(self) -> None:
            _trace(ctx, "A:exit")
            _fx(ctx, "A:exit")

    kernel = KernelLifecycle(
        [
            {"packageMeta": {"id": "kdp", "role": "core", "order": 0}, "Init": SuspendedInit},
            traced_core(ctx, "B", 1),
        ],
        _def_logger(ctx),
    )

    def business() -> None:
        _trace(ctx, "business")

    running = kernel.run({"appId": "block"}, business)

    async def failure_task() -> Any:
        try:
            await running
            return None
        except Exception as e:
            return e

    failure = asyncio.get_running_loop().create_task(failure_task())
    await entered.promise
    state = {"closed": False}
    closing_flight = kernel.aclose()

    async def mark_closed() -> None:
        await closing_flight
        state["closed"] = True

    closing_task = asyncio.get_running_loop().create_task(mark_closed())
    await asyncio.sleep(0)
    closed_before_release = state["closed"]
    gate_p.release()
    await closing_task
    result = await failure
    return {"closedBeforeRelease": closed_before_release, "runName": err_name(result), "runMessage": str(result)}


async def s_parallel_children_grandchild_rejected(ctx: Any, _args: list) -> Any:
    cause = JsError("first nested failure")
    gate_p = _Gate()
    child_started = _Gate()
    logs: list[dict] = []

    class FailedChild:
        def start(self, _ic: Any) -> None:
            _trace(ctx, "failed:init")
            raise cause

        def aclose(self) -> None:
            _trace(ctx, "failed:exit")

    class GrandChild:
        def start(self, _ic: Any) -> None:
            _trace(ctx, "grand:init")

    class SlowChild:
        def start(self, c: Any) -> Any:
            _trace(ctx, "slow:init")
            child_started.release()

            async def body() -> None:
                await gate_p.promise
                try:
                    await c["enter"](GrandChild(), "grand-child")
                    _trace(ctx, "grand:accepted")
                except Exception:
                    _trace(ctx, "grand:rejected")

            return body()

        def aclose(self) -> None:
            _trace(ctx, "slow:exit")

    class Parent:
        def start(self, c: Any) -> Any:
            _trace(ctx, "parent:init")
            e1 = c["enter"](FailedChild(), "failed-child")
            e2 = c["enter"](SlowChild(), "slow-child")

            async def both() -> None:
                await asyncio.gather(e1, e2)

            return both()

        def aclose(self) -> None:
            _trace(ctx, "parent:exit")

    kernel = KernelLifecycle(
        [{"packageMeta": {"id": "kdp", "role": "core", "order": 0}, "Init": Parent}],
        _LogAdapter(lambda r: logs.append(r)),
    )
    starting = kernel.start({"appId": "parallel"})

    async def observed_task() -> Any:
        try:
            await starting
            return None
        except Exception as e:
            return e

    observed = asyncio.get_running_loop().create_task(observed_task())
    await child_started.promise
    close_p = kernel.aclose()
    gate_p.release()
    await close_p
    failure = await observed
    return {"rootSame": failure is cause, "logs": logs}


async def s_concurrent_execute_close_barrier(ctx: Any, _args: list) -> Any:
    state = {"exited": False}
    first_gate = _Gate()
    second_gate = _Gate()

    def kdp_exit() -> None:
        _trace(ctx, "exit")
        state["exited"] = True

    kernel = KernelLifecycle(
        [make_core("kdp", 0, start=lambda _ic: _trace(ctx, "init"), exit=kdp_exit)],
        _def_logger(ctx),
    )
    await kernel.start({"appId": "long-lived"})

    def first_biz() -> Any:
        _trace(ctx, "first:start")

        async def body() -> int:
            await first_gate.promise
            _trace(ctx, "first:end")
            return 1

        return body()

    def second_biz() -> Any:
        _trace(ctx, "second:start")

        async def body() -> int:
            await second_gate.promise
            _trace(ctx, "second:end")
            return 2

        return body()

    first = _capture(kernel.execute(first_biz))
    second = _capture(kernel.execute(second_biz))

    closing_flight = kernel.aclose()

    async def mark_closed() -> None:
        await closing_flight
        state["closed"] = True

    closing_task = asyncio.get_running_loop().create_task(mark_closed())
    third_outcome = await _capture(kernel.execute(lambda: (_trace(ctx, "must-not-enter"), 0)[1]))
    if third_outcome[0] == "return":
        third_value = "resolved"
    else:
        _trace(ctx, "third:rejected")
        third_value = err_name(third_outcome[1])
    await asyncio.sleep(0)
    closed_after_tick = state.get("closed", False)
    second_gate.release()
    second_res = await second
    closed_after_second = state.get("closed", False)
    exited_after_second = state["exited"]
    first_gate.release()
    first_res = await first
    await closing_task
    await kernel.aclose()
    assert third_value == "LifecycleClosingError"
    return {
        "thirdOutcome": third_value,
        "closedAfterTick": closed_after_tick,
        "closedAfterSecond": closed_after_second,
        "exitedAfterSecond": exited_after_second,
        "firstValue": first_res[1],
        "secondValue": second_res[1],
    }


async def s_close_waits_failing_business_keeps_root(ctx: Any, _args: list) -> Any:
    root_cause = JsError("business private root failure")
    started = _Gate()
    gate_p = _Gate()
    logs: list[dict] = []
    kernel = KernelLifecycle(
        [traced_core(ctx, "resource", 0, label="resource")],
        _LogAdapter(lambda log: logs.append(log)),
    )

    def business() -> Any:
        _trace(ctx, "business:started")
        started.release()

        async def body() -> Any:
            await gate_p.promise
            raise root_cause

        return body()

    running = kernel.run({"appId": "biz-close"}, business)
    captured = _capture(running)
    await started.promise
    closing = kernel.aclose()
    log_count_before_release = len(logs)
    gate_p.release()
    await closing
    kind, err = await captured
    assert kind == "throw"
    return {"rootSame": err is root_cause, "logCountBeforeRelease": log_count_before_release, "logs": logs}


async def s_exit_errors_continue_sanitized(ctx: Any, _args: list) -> Any:
    kernel = KernelLifecycle([
        traced_core(ctx, "kdp", 0, failExit=True, exitMessage="sensitive kdp password=abc"),
        traced_core(ctx, "sdk", 1, failExit=True, exitMessage="sensitive sdk token=def"),
        traced_core(ctx, "biz", 2, failExit=True, exitMessage="sensitive biz key=ghi"),
    ], _def_logger(ctx))
    return await kernel.run({"appId": "exit-fail"}, lambda: "biz-value")


async def s_reentrant_and_repeated_close(ctx: Any, _args: list) -> Any:
    owner: dict[str, Any] = {}

    def a_exit() -> None:
        _trace(ctx, "A:exit")
        _fx(ctx, "A:exit")
        owner["kernel"].aclose()

    def b_exit() -> None:
        _trace(ctx, "B:exit")
        _fx(ctx, "B:exit")
        owner["kernel"].aclose()

    a = make_core("A", 0, start=lambda _ic: (_trace(ctx, "A:init"), _fx(ctx, "A:start"), None)[2], exit=a_exit)
    b = make_core("B", 2, start=lambda _ic: (_trace(ctx, "B:init"), _fx(ctx, "B:start"), None)[2], exit=b_exit)
    kernel = KernelLifecycle([a, b], _def_logger(ctx))
    owner["kernel"] = kernel
    await kernel.start({"appId": "reentrant"})
    await asyncio.gather(kernel.aclose(), kernel.aclose(), kernel.aclose())
    await kernel.aclose()
    return "closed"


async def s_same_element_twice_disposed_once(ctx: Any, _args: list) -> Any:
    class SharedChild:
        def start(self, _ic: Any) -> None:
            _trace(ctx, "child:init")

        def aclose(self) -> None:
            _trace(ctx, "child:exit")
            _fx(ctx, "child:exit")
            raise JsError("child exit secret")

    class Parent:
        async def start(self, c: Any) -> None:
            _trace(ctx, "parent:init")
            el = SharedChild()
            await c["enter"](el, "first-name")
            await c["enter"](el, "second-name")

        def aclose(self) -> None:
            _trace(ctx, "parent:exit")

    kernel = KernelLifecycle(
        [{"packageMeta": {"id": "kdp", "role": "core", "order": 0}, "Init": Parent}],
        _def_logger(ctx),
    )
    await kernel.start({"appId": "dup"})
    await kernel.aclose()
    return "done"


async def s_optional_exit_absent(ctx: Any, _args: list) -> Any:
    cores = [
        traced_core(ctx, "plain1", 0, noExit=True),
        traced_core(ctx, "withExit", 1),
        traced_core(ctx, "plain2", 2, noExit=True),
    ]
    kernel = KernelLifecycle(cores, _def_logger(ctx))
    value = await kernel.run({"appId": "opt-exit"}, lambda: "ok")
    after = await _capture(kernel.execute(lambda: 1))
    after_name = None if after[0] == "return" else err_name(after[1])
    return {"value": value, "after": after_name}


async def s_start_twice_rejected(ctx: Any, _args: list) -> Any:
    kernel = KernelLifecycle([traced_core(ctx, "kdp", 0)], _def_logger(ctx))
    await kernel.start({"appId": "first"})
    try:
        await kernel.start({"appId": "second"})
    except Exception as error:
        await kernel.aclose()
        raise error
    raise JsError("second start unexpectedly resolved")


async def s_start_after_close_still_start_once(ctx: Any, _args: list) -> Any:
    kernel = KernelLifecycle([traced_core(ctx, "kdp", 0)], _def_logger(ctx))
    await kernel.aclose()
    sk, sv = await _capture(kernel.start({"appId": "late"}))
    xk, xv = await _capture(kernel.execute(lambda: 1))
    return {
        "startError": {"name": err_name(sv), "message": str(sv)} if sk == "throw" else None,
        "execError": {"name": err_name(xv), "message": str(xv)} if xk == "throw" else None,
    }


async def s_execute_outside_running_rejected(ctx: Any, _args: list) -> Any:
    biz_calls = 0

    def business() -> int:
        nonlocal biz_calls
        biz_calls += 1
        _trace(ctx, "must-not-run")
        return 0

    kernel = KernelLifecycle([traced_core(ctx, "kdp", 0)], _def_logger(ctx))
    bk, bv = await _capture(kernel.execute(business))
    before = {"name": err_name(bv), "message": str(bv)} if bk == "throw" else None
    await kernel.start({"appId": "ok"})
    during = await kernel.execute(lambda: 5)
    await kernel.aclose()
    ak, av = await _capture(kernel.execute(business))
    after = {"name": err_name(av), "message": str(av)} if ak == "throw" else None
    return {"before": before, "during": during, "after": after, "bizCalls": biz_calls}


async def s_execute_sync_throw_root_passthrough(ctx: Any, args: list) -> Any:
    context, root_error = args[0], args[1]
    kernel = KernelLifecycle([traced_core(ctx, "kdp", 0)], _def_logger(ctx))
    await kernel.start(context)

    def business() -> Any:
        raise root_error

    return await kernel.execute(business)


async def s_execute_undefined_null_and_outcome_passthrough(ctx: Any, _args: list) -> Any:
    kernel = KernelLifecycle([traced_core(ctx, "kdp", 0)], _def_logger(ctx))
    await kernel.start({"appId": "vals"})
    r1 = await kernel.execute(lambda: ORACLE_UNDEFINED)
    r2 = await kernel.execute(lambda: None)
    r3 = await kernel.execute(lambda: {"status": "UNKNOWN", "reason": {"code": "NOT_KNOWN", "message": "No fact"}})
    await kernel.aclose()
    return [r1, r2, r3]


async def s_concurrent_execute_errors_and_logs(ctx: Any, _args: list) -> Any:
    err1 = JsError("first secret A")
    err2 = JsError("second secret B")
    g1 = _Gate()
    g2 = _Gate()
    kernel = KernelLifecycle([traced_core(ctx, "kdp", 0)], _def_logger(ctx))
    await kernel.start({"appId": "multi"})

    def b1() -> Any:
        _trace(ctx, "b1:start")

        async def body() -> None:
            await g1.promise
            raise err1

        return body()

    def b2() -> Any:
        _trace(ctx, "b2:start")

        async def body() -> None:
            await g2.promise
            raise err2

        return body()

    def b3() -> str:
        _trace(ctx, "b3:run")
        return "ok-3"

    f1 = _capture(kernel.execute(b1))
    f2 = _capture(kernel.execute(b2))
    f3 = _capture(kernel.execute(b3))
    g1.release()
    k1, e1 = await f1
    assert k1 == "throw"
    r1 = {"same": e1 is err1, "message": str(e1)}
    g2.release()
    k2, e2 = await f2
    assert k2 == "throw"
    r2 = {"same": e2 is err2, "message": str(e2)}
    k3, v3 = await f3
    assert k3 == "return"
    await kernel.aclose()
    return {"r1": r1, "r2": r2, "v3": v3}


async def s_run_happy_path(ctx: Any, _args: list) -> Any:
    cores = [
        traced_core(ctx, "third", 3),
        traced_core(ctx, "none", 2, noInit=True),
        traced_core(ctx, "first", 1),
    ]
    kernel = KernelLifecycle(cores, _def_logger(ctx))

    def business() -> Any:
        _trace(ctx, "business:run")

        async def body() -> dict:
            await asyncio.sleep(0)
            return {"total": 42}

        return body()

    return await kernel.run({"appId": "happy"}, business)


async def s_run_init_failure_skips_business(ctx: Any, _args: list) -> Any:
    cores = [
        traced_core(ctx, "ok", 0),
        traced_core(ctx, "bad", 1, failInit=True, initMessage="run init secret"),
    ]
    kernel = KernelLifecycle(cores, _def_logger(ctx))

    def business() -> str:
        _trace(ctx, "business:ran")
        _fx(ctx, "business:ran")
        return "unreachable"

    return await kernel.run({"appId": "run-fail"}, business)


async def s_logger_throws_sync_preserved(ctx: Any, _args: list) -> Any:
    primary = JsError("primary")
    kernel = KernelLifecycle(
        [
            traced_core(ctx, "kdp", 0),
            traced_core(ctx, "sdk", 1, failExit=True, exitMessage="exit secret"),
        ],
        _LogAdapter(lambda _r: (_fx(ctx, "logger-attempt"), _raise(JsError("logger secret failure")))[1]),
    )
    await kernel.start({"appId": "logger-sync"})

    def business() -> Any:
        _trace(ctx, "business")
        raise primary

    try:
        await kernel.execute(business)
    except Exception as error:
        await kernel.aclose()
        raise error
    return "unreachable"


async def s_logger_rejects_async_preserved(ctx: Any, _args: list) -> Any:
    primary = JsError("primary")

    class RejectingLogger:
        def error(self, record: dict) -> Any:
            _trace(ctx, "log:" + record["stage"])

            async def fail() -> None:
                await asyncio.sleep(0)
                raise JsError("synthetic-logger-failure")

            return fail()

    kernel = KernelLifecycle(
        [
            traced_core(ctx, "kdp", 0),
            traced_core(ctx, "sdk", 1, failExit=True, exitMessage="exit secret"),
        ],
        RejectingLogger(),
    )
    caught = None

    def business() -> Any:
        raise primary

    try:
        await kernel.run({"appId": "logger-async"}, business)
    except Exception as error:
        caught = error
    await asyncio.sleep(0.01)
    raise caught


async def s_logger_hanging_promise_does_not_block(ctx: Any, _args: list) -> Any:
    def hanging_error(_record: dict) -> Any:
        _fx(ctx, "logger-called")
        return asyncio.get_running_loop().create_future()

    kernel = KernelLifecycle(
        [
            traced_core(ctx, "kdp", 0),
            traced_core(ctx, "bad", 1, failInit=True, initMessage="Init failure: bad"),
        ],
        _LogAdapter(hanging_error),
    )
    await kernel.start({"appId": "logger-hang"})
    return "unreachable"


async def s_enter_undefined_and_null_component_id(ctx: Any, _args: list) -> Any:
    class FirstNamed:
        def start(self, _ic: Any) -> None:
            _trace(ctx, "first:start")

        def aclose(self) -> None:
            _trace(ctx, "first:exit")
            raise JsError("f secret")

    class SecondNamed:
        def start(self, _ic: Any) -> None:
            _trace(ctx, "second:start")

        def aclose(self) -> None:
            _trace(ctx, "second:exit")
            raise JsError("s secret")

    async def parent_start(c: Any) -> None:
        await c["enter"](FirstNamed(), BASE_UNDEFINED)
        await c["enter"](SecondNamed(), None)

    parent = make_core("parent", 0, start=parent_start, exit=lambda: _trace(ctx, "parent:exit"))
    kernel = KernelLifecycle([parent], _def_logger(ctx))
    await kernel.start({"appId": "undef-null"})
    await kernel.aclose()
    return "done"


async def s_package_id_invalid_sanitized_in_log(ctx: Any, _args: list) -> Any:
    cores = [
        traced_core(ctx, "p0", 0, metaId="bad id/密钥\n", failExit=True, exitMessage="e0 secret"),
        traced_core(ctx, "p1", 1, metaId="x" * 101, failExit=True, exitMessage="e1 secret"),
        traced_core(ctx, "p2", 2, metaId="ok-id_2", failExit=True, exitMessage="e2 secret"),
    ]
    kernel = KernelLifecycle(cores, _def_logger(ctx))
    return await kernel.run({"appId": "pkg-id"}, lambda: "done")


async def s_order_negative_fractional_numeric(ctx: Any, _args: list) -> Any:
    cores = [
        traced_core(ctx, "b", 0.5),
        traced_core(ctx, "a", 2.5),
        traced_core(ctx, "z", -10),
        traced_core(ctx, "m", -2.5),
        traced_core(ctx, "y", 0),
    ]
    kernel = KernelLifecycle(cores, _def_logger(ctx))
    await kernel.start({"appId": "num-order"})
    original_order = [c["packageMeta"]["id"] for c in cores]
    await kernel.aclose()
    return {"originalOrder": original_order}


async def s_enter_after_start_phase_rejected(ctx: Any, _args: list) -> Any:
    box: dict[str, Any] = {}
    late_calls = [0]

    def late_start(_ic: Any) -> None:
        late_calls[0] += 1

    late_elem = make_elem("late", start=late_start)
    core = make_core(
        "kdp",
        0,
        start=lambda c: (box.__setitem__("enter", c["enter"]), _trace(ctx, "kdp:start"), None)[2],
        exit=lambda: _trace(ctx, "kdp:exit"),
    )
    kernel = KernelLifecycle([core], _def_logger(ctx))
    await kernel.start({"appId": "late-enter"})
    rk, rv = await _capture(box["enter"](late_elem, "late-child"))
    await kernel.aclose()
    sk, sv = await _capture(box["enter"](late_elem, "late-child"))
    return {
        "runningErr": {"name": err_name(rv), "message": str(rv)} if rk == "throw" else None,
        "stoppedErr": {"name": err_name(sv), "message": str(sv)} if sk == "throw" else None,
        "lateStartCalls": late_calls[0],
    }


async def s_execute_before_start_escapes_closing_error(ctx: Any, _args: list) -> Any:
    kernel = KernelLifecycle([], _def_logger(ctx))
    return await kernel.execute(lambda: 1)


async def s_init_null_start_rejects_typeerror(ctx: Any, _args: list) -> Any:
    # HYG2：`Init: None` 是显式 JSON null（kernel-lifecycle.ts:142 只豁免缺失）→
    # `new core.Init()` 失败形态 → start 记 DH_KDP_UNHANDLED 后重抛 V8 同文案 TypeError。
    cores = [{"packageMeta": {"id": "kdp", "role": "core", "order": 0}, "Init": None}]
    kernel = KernelLifecycle(cores, _def_logger(ctx))
    await kernel.start({"appId": "hyg2-init-null"})


async def s_logger_null_silent(ctx: Any, _args: list) -> Any:
    # HYG2：logger 参数默认值只替换 undefined（kernel-lifecycle.ts:110）；显式 null 保留 →
    # log() 抛错被 try/except 吞掉 → init/exit 失败全程静默，原始 err 照常重抛。
    cores = [traced_core(ctx, "bad", 0, failInit=True, initMessage="init boom",
                         failExit=True, exitMessage="exit boom")]
    kernel = KernelLifecycle(cores, None)
    await kernel.start({"appId": "hyg2-logger-null"})


SCRIPTS = {
    "lifecycle/order-skip-reverse-exit": s_order_skip_reverse_exit,
    "lifecycle/stable-order-ties": s_stable_order_ties,
    "lifecycle/empty-cores": s_empty_cores,
    "lifecycle/no-init-only-cores": s_no_init_only_cores,
    "lifecycle/context-spread-and-enter-fallback": s_context_spread_and_enter_fallback,
    "lifecycle/component-id-sanitize": s_component_id_sanitize,
    "lifecycle/three-packages-second-start-fails": s_three_packages_second_start_fails,
    "lifecycle/init-constructor-throws-unentered": s_init_constructor_throws_unentered,
    "lifecycle/init-async-reject-rich-error": s_init_async_reject_rich_error,
    "lifecycle/nested-child-enter-fails": s_nested_child_enter_fails,
    "lifecycle/concurrent-close-during-start": s_concurrent_close_during_start,
    "lifecycle/concurrent-close-second-fails-l3": s_concurrent_close_second_fails_l3,
    "lifecycle/close-during-suspended-init-blocks": s_close_during_suspended_init_blocks,
    "lifecycle/parallel-children-grandchild-rejected": s_parallel_children_grandchild_rejected,
    "lifecycle/concurrent-execute-close-barrier": s_concurrent_execute_close_barrier,
    "lifecycle/close-waits-failing-business-keeps-root": s_close_waits_failing_business_keeps_root,
    "lifecycle/exit-errors-continue-sanitized": s_exit_errors_continue_sanitized,
    "lifecycle/reentrant-and-repeated-close": s_reentrant_and_repeated_close,
    "lifecycle/same-element-twice-disposed-once": s_same_element_twice_disposed_once,
    "lifecycle/optional-exit-absent": s_optional_exit_absent,
    "lifecycle/start-twice-rejected": s_start_twice_rejected,
    "lifecycle/start-after-close-still-start-once": s_start_after_close_still_start_once,
    "lifecycle/execute-outside-running-rejected": s_execute_outside_running_rejected,
    "lifecycle/execute-sync-throw-root-passthrough": s_execute_sync_throw_root_passthrough,
    "lifecycle/execute-undefined-null-and-outcome-passthrough": s_execute_undefined_null_and_outcome_passthrough,
    "lifecycle/concurrent-execute-errors-and-logs": s_concurrent_execute_errors_and_logs,
    "lifecycle/run-happy-path": s_run_happy_path,
    "lifecycle/run-init-failure-skips-business": s_run_init_failure_skips_business,
    "lifecycle/logger-throws-sync-preserved": s_logger_throws_sync_preserved,
    "lifecycle/logger-rejects-async-preserved": s_logger_rejects_async_preserved,
    "lifecycle/logger-hanging-promise-does-not-block": s_logger_hanging_promise_does_not_block,
    "lifecycle/enter-undefined-and-null-component-id": s_enter_undefined_and_null_component_id,
    "lifecycle/package-id-invalid-sanitized-in-log": s_package_id_invalid_sanitized_in_log,
    "lifecycle/order-negative-fractional-numeric": s_order_negative_fractional_numeric,
    "lifecycle/enter-after-start-phase-rejected": s_enter_after_start_phase_rejected,
    "lifecycle/execute-before-start-escapes-closing-error": s_execute_before_start_escapes_closing_error,
    "lifecycle/init-null-start-rejects-typeerror": s_init_null_start_rejects_typeerror,
    "lifecycle/logger-null-silent": s_logger_null_silent,
}
