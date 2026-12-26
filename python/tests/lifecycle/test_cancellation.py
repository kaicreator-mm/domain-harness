"""Explicit cancellation-isolation tests for the README §3.5 promises.

Each test pins one commitment with an assertion that fails on the broken behavior where
``await`` of a ``_Flight`` would propagate ``asyncio.Task.cancel()`` into the shared
startup/shutdown/business Task (the Python-default cancellation chain): the shared Task
must instead keep running to its natural end, phases still reach ``running``/``stopped``,
Exit order stays identical, other awaiters still receive the same result or the same
original exception object, and abandoned awaitables never leak unretrieved-exception
reports.
"""

from __future__ import annotations

import asyncio
import gc
import logging
from typing import Any

from domain_harness.lifecycle import KernelLifecycle

from .helpers import CollectingLogger, loop_error_recorder


def _assert_clean(recwarn: Any, caplog: Any) -> None:
    assert list(recwarn) == [], f"unexpected warnings: {[str(w.message) for w in recwarn]}"
    asyncio_logs = [r.getMessage() for r in caplog.records if r.name == "asyncio"]
    assert asyncio_logs == [], f"unexpected asyncio loop errors: {asyncio_logs}"


async def _settle(count: int = 6) -> None:
    for _ in range(count):
        await asyncio.sleep(0)


async def _cancelled(awaitable: Any) -> str:
    try:
        await awaitable
    except asyncio.CancelledError:
        return "cancelled"
    return "completed"


async def _catch(awaitable: Any) -> BaseException:
    try:
        value = await awaitable
    except BaseException as exc:
        return exc
    raise AssertionError(f"expected rejection but resolved with {value!r}")


def test_cancelled_start_awaiter_does_not_cancel_shared_init_or_break_lifecycle(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        gate = loop.create_future()
        entered = loop.create_future()
        events: list[str] = []
        logger = CollectingLogger()

        class SlowCore:
            async def start(self, _ctx: Any) -> None:
                events.append("a:start")
                entered.set_result(None)
                await gate
                events.append("a:finish")

            def aclose(self) -> None:
                events.append("a:exit")

        k = KernelLifecycle([
            {"packageMeta": {"id": "a", "role": "core", "order": 1}, "Init": SlowCore},
        ], logger)
        with loop_error_recorder() as loop_errors:
            flight = k.start({"appId": "c1"})
            # 阶段检查仍在调用当下同步执行（先于任何 await）。
            assert k._phase == "starting", "start must set the phase synchronously at call time"
            X = asyncio.create_task(_cancelled(flight))
            await entered
            await _settle()
            X.cancel()
            assert await X == "cancelled", "the cancelled awaiter must observe its own cancellation"
            # 错误实现（取消沿 _fut_waiter 传播进共享 Task）会在这两条断言失败。
            assert flight._fut.cancelled() is False, "shared start guard Task must survive awaiter cancellation"
            assert k._init_flight._fut.cancelled() is False, "shared init Task must survive awaiter cancellation"
            gate.set_result(None)
            done, pending = await asyncio.wait([k._init_flight._fut, flight._fut], timeout=2)
            assert pending == set() and flight._fut.cancelled() is False
            assert k._phase == "running", "lifecycle must reach running after the cancelled awaiter"
            assert events == ["a:start", "a:finish"]
            assert logger.records == []
            assert loop_errors == []
            assert await k.execute(lambda: 42) == 42
            await k.aclose()
            assert k._phase == "stopped"
            assert events == ["a:start", "a:finish", "a:exit"]

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_cancelled_close_awaiter_does_not_cancel_shared_exit_or_change_order(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        gate = loop.create_future()
        b_exiting = loop.create_future()
        events: list[str] = []
        logger = CollectingLogger()

        class Elem:
            def __init__(self, tag: str) -> None:
                self.tag = tag

            def start(self, _ctx: Any) -> None:
                events.append("start:" + self.tag)

            async def aclose(self) -> None:
                if self.tag == "b":
                    b_exiting.set_result(None)
                    await gate
                events.append("exit:" + self.tag)

        k = KernelLifecycle([
            {"packageMeta": {"id": "a", "role": "core", "order": 0}, "Init": lambda: Elem("a")},
            {"packageMeta": {"id": "b", "role": "core", "order": 1}, "Init": lambda: Elem("b")},
        ], logger)
        await k.start({"appId": "c2"})
        with loop_error_recorder() as loop_errors:
            close_flight = k.aclose()
            assert k._phase == "stopping", "aclose must set stopping synchronously at call time"
            assert k.aclose() is close_flight, "repeated aclose must return the identical awaitable"
            # send/throw 驱动路径的等待者：_Flight 直接作为 Task 协程体。
            M = asyncio.create_task(close_flight)
            await b_exiting
            await _settle()
            M.cancel()
            assert await _cancelled(M) == "cancelled"
            assert close_flight._fut.cancelled() is False, "shared close Task must survive awaiter cancellation"
            assert events == ["start:a", "start:b"], "no Exit may complete past the gate before release"
            gate.set_result(None)
            done, pending = await asyncio.wait([close_flight._fut], timeout=2)
            assert pending == set() and close_flight._fut.cancelled() is False
            assert events == ["start:a", "start:b", "exit:b", "exit:a"], (
                "Exit order must match the uncanceled reverse-stack order")
            assert k._phase == "stopped"
            # 同一对象在某个等待者被取消后仍可重复 await。
            assert await close_flight is None
            assert logger.records == []
            assert loop_errors == []

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_cancelled_execute_awaiter_does_not_cancel_shared_business(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        gate = loop.create_future()
        biz_started = loop.create_future()
        events: list[str] = []
        logger = CollectingLogger()
        payload = {"v": 7}

        k = KernelLifecycle([], logger)
        with loop_error_recorder() as loop_errors:
            await k.start({"appId": "c3"})
            # TS async execute 的同步前缀：同步业务体在调用当下执行。
            ran: list[Any] = []
            sync_flight = k.execute(lambda: ran.append("sync-biz"))
            assert ran == ["sync-biz"], "execute must run a sync business at call time"
            assert await sync_flight is None

            async def biz() -> dict[str, int]:
                events.append("biz:start")
                biz_started.set_result(None)
                await gate
                events.append("biz:end")
                return payload

            flight = k.execute(biz)
            business_futs = frozenset(k._business_flights)
            assert len(business_futs) == 1
            X = asyncio.create_task(_cancelled(flight))
            await biz_started
            await _settle()
            X.cancel()
            assert await X == "cancelled"
            assert flight._fut.cancelled() is False, "shared business guard Task must survive awaiter cancellation"
            assert all(f.cancelled() is False for f in business_futs), (
                "the registered business Task must survive awaiter cancellation")
            gate.set_result(None)
            done, pending = await asyncio.wait([flight._fut, *business_futs], timeout=2)
            assert pending == set()
            assert events == ["biz:start", "biz:end"], "the business must run to its natural end"
            await k.aclose()
            assert k._phase == "stopped", "close barrier must not hang on the abandoned business"
            assert logger.records == []
            assert loop_errors == []
            assert ran == ["sync-biz"]

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_cancelled_run_awaiter_lets_full_run_complete(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        gate = loop.create_future()
        biz_started = loop.create_future()
        events: list[str] = []
        logger = CollectingLogger()

        class Elem:
            def start(self, _ctx: Any) -> None:
                events.append("init")

            def aclose(self) -> None:
                events.append("exit")

        async def business() -> str:
            events.append("biz")
            biz_started.set_result(None)
            await gate
            return "run-value"

        k = KernelLifecycle([
            {"packageMeta": {"id": "a", "role": "core", "order": 0}, "Init": Elem},
        ], logger)
        with loop_error_recorder() as loop_errors:
            flight = k.run({"appId": "c4"}, business)
            X = asyncio.create_task(_cancelled(flight))
            await biz_started
            await _settle()
            X.cancel()
            assert await X == "cancelled"
            run_task = flight._fut
            assert run_task.cancelled() is False, "shared run Task must survive awaiter cancellation"
            gate.set_result(None)
            done, pending = await asyncio.wait([run_task], timeout=2)
            assert pending == set() and run_task.cancelled() is False
            assert events == ["init", "biz", "exit"], (
                "run must complete start -> business -> Exit despite the cancelled awaiter")
            assert k._phase == "stopped"
            assert logger.records == []
            assert loop_errors == []

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_wait_for_start_timeout_leaves_kernel_usable(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        gate = loop.create_future()
        entered = loop.create_future()
        events: list[str] = []
        logger = CollectingLogger()

        class SlowCore:
            async def start(self, _ctx: Any) -> None:
                events.append("a:start")
                entered.set_result(None)
                await gate
                events.append("a:finish")

            def aclose(self) -> None:
                events.append("a:exit")

        k = KernelLifecycle([
            {"packageMeta": {"id": "a", "role": "core", "order": 1}, "Init": SlowCore},
        ], logger)
        with loop_error_recorder() as loop_errors:
            try:
                await asyncio.wait_for(k.start({"appId": "c5"}), 0.02)
            except TimeoutError:
                pass
            else:
                raise AssertionError("wait_for must time out while init is gated")
            assert k._init_flight is not None
            assert k._init_flight._fut.cancelled() is False, (
                "wait_for timeout must not cancel the shared init Task")
            gate.set_result(None)
            done, pending = await asyncio.wait([k._init_flight._fut], timeout=2)
            assert pending == set()
            assert k._phase == "running"
            assert events == ["a:start", "a:finish"]
            assert await k.execute(lambda: "after-timeout") == "after-timeout"
            await k.aclose()
            assert k._phase == "stopped"
            assert events == ["a:start", "a:finish", "a:exit"]
            assert logger.records == []
            assert loop_errors == []

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_multiple_awaiters_share_result_and_one_cancel_is_independent(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        gate = loop.create_future()
        logger = CollectingLogger()
        payload = {"share": True}
        k = KernelLifecycle([], logger)
        await k.start({"appId": "c6"})

        async def biz() -> dict[str, bool]:
            await gate
            return payload

        with loop_error_recorder() as loop_errors:
            flight = k.execute(biz)
            results: dict[str, Any] = {}

            async def awaiter(name: str) -> None:
                try:
                    results[name] = await flight
                except asyncio.CancelledError:
                    results[name] = "cancelled"

            w1 = asyncio.create_task(awaiter("w1"))
            w2 = asyncio.create_task(awaiter("w2"))
            w3 = asyncio.create_task(awaiter("w3"))
            await _settle()
            w1.cancel()
            gate.set_result(None)
            await asyncio.gather(w1, w2, w3)
            assert results["w1"] == "cancelled", "the cancelled awaiter must observe its own cancellation"
            assert results["w2"] is payload and results["w3"] is payload, (
                "surviving awaiters must receive the same result object despite one cancelled awaiter")
            assert flight._fut.cancelled() is False
            assert await flight is payload, "the same flight remains awaitable and returns the same object"
            g1, g2 = await asyncio.gather(flight, flight)
            assert g1 is payload and g2 is payload, "gather over the same flight twice shares one result"
            await k.aclose()
            assert logger.records == []
            assert loop_errors == []

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_multiple_awaiters_get_original_exception_and_single_log(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        gate = loop.create_future()
        logger = CollectingLogger()
        root = ValueError("biz root 7")
        k = KernelLifecycle([], logger)
        await k.start({"appId": "c7"})

        async def biz() -> None:
            await gate
            raise root

        with loop_error_recorder() as loop_errors:
            flight = k.execute(biz)
            caught: dict[str, Any] = {}

            async def catcher(name: str) -> None:
                try:
                    await flight
                    caught[name] = "completed"
                except asyncio.CancelledError:
                    caught[name] = "cancelled"
                except BaseException as exc:
                    caught[name] = exc

            x1 = asyncio.create_task(catcher("x1"))
            x2 = asyncio.create_task(catcher("x2"))
            x3 = asyncio.create_task(catcher("x3"))
            await _settle()
            x1.cancel()
            gate.set_result(None)
            await asyncio.gather(x1, x2, x3)
            assert caught["x1"] == "cancelled"
            assert caught["x2"] is root and caught["x3"] is root, (
                "every surviving awaiter must receive the ORIGINAL exception object")
            assert logger.records == [{
                "event": "DH_KDP_UNHANDLED",
                "stage": "business",
                "message": "An unhandled business execution error reached KDP",
            }], "the business failure must log exactly once regardless of awaiter count"
            assert set(logger.records[0]) == {"event", "stage", "message"}
            assert flight._fut.cancelled() is False
            assert await _catch(flight) is root, "re-awaiting the same flight rejects with the same exception object"
            await k.aclose()
            assert loop_errors == []

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_abandoned_awaitables_never_leak_unretrieved_exceptions(recwarn: Any, caplog: Any) -> None:
    caplog.set_level(logging.ERROR)

    class BoomInit:
        def start(self, _ctx: Any) -> None:
            raise ValueError("init boom abandoned")

        def aclose(self) -> None:
            return None

    async def scenario() -> None:
        events: list[str] = []

        class Tracked:
            def start(self, _ctx: Any) -> None:
                events.append("tracked:start")

            def aclose(self) -> None:
                events.append("tracked:exit")

        with loop_error_recorder() as loop_errors:
            # (a) 二次 start 的已拒绝 flight 被放弃（永不 await）。
            k1 = KernelLifecycle([], CollectingLogger())
            first = k1.start({"appId": "a1"})
            await first
            second = k1.start({"appId": "a2"})
            del second

            # (b) init 失败的 start flight 被放弃。
            k2 = KernelLifecycle([
                {"packageMeta": {"id": "boom", "role": "core", "order": 0}, "Init": BoomInit},
            ], CollectingLogger())
            failing = k2.start({"appId": "a3"})
            del failing

            # (c) 失败的 execute 被放弃。
            k3 = KernelLifecycle([], CollectingLogger())
            await k3.start({"appId": "a4"})

            def bad_business() -> None:
                raise ValueError("biz boom abandoned")

            bad = k3.execute(bad_business)
            del bad

            # (d) 成功的 execute 被放弃。
            good = k3.execute(lambda: 42)
            del good

            # (e) run 被放弃：整条 start -> business -> Exit 管线照常完成。
            k4 = KernelLifecycle([
                {"packageMeta": {"id": "t", "role": "core", "order": 0}, "Init": Tracked},
            ], CollectingLogger())
            abandoned_run = k4.run({"appId": "a5"}, lambda: events.append("run:biz"))
            del abandoned_run

            # (f) aclose 被放弃。
            closing = k3.aclose()
            del closing

            await asyncio.sleep(0.05)
            gc.collect()
            await asyncio.sleep(0.02)
            assert loop_errors == [], "abandoned awaitables must not report unretrieved task exceptions"

        assert k1._phase == "running" and k2._phase == "stopped"
        assert k3._phase == "stopped" and k4._phase == "stopped"
        assert events == ["tracked:start", "run:biz", "tracked:exit"]
        # 放弃之后生命周期仍可用：k1 仍能正常关闭。
        await k1.aclose()
        assert k1._phase == "stopped"

    asyncio.run(scenario())
    assert list(recwarn) == [], [str(w.message) for w in recwarn]
    assert [r.getMessage() for r in caplog.records if r.name == "asyncio"] == []
