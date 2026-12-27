"""Direct behavioral and edge-case tests for ``domain_harness.lifecycle.KernelLifecycle``.

Manual expectations here are derived from ``kernel-lifecycle.ts`` and its TS unit tests (cited in
test names/docstrings), independent of the recorded JSONL comparison. Every test asserts zero
warnings and zero event-loop exception-handler reports.
"""

from __future__ import annotations

import asyncio
import gc
import json
import logging
import math
from dataclasses import dataclass
from typing import Any

from domain_harness.base import UNDEFINED
from domain_harness.lifecycle import KernelLifecycle, LifecycleClosingError
from dh_oracle.tagged import UNDEFINED as ORACLE_UNDEFINED

from .helpers import CollectingLogger, loop_error_recorder

SECRET_MARKERS = ("sk-live-", "password=", "SECRET_", "credential-", "token=")


def _assert_no_secret_in_logs(records: list[dict[str, Any]], secrets: list[str] | tuple[str, ...] = ()) -> None:
    blob = json.dumps(records, ensure_ascii=False)
    for marker in (*SECRET_MARKERS, *secrets):
        assert marker not in blob, f"secret marker {marker!r} leaked in logs: {blob}"


def _assert_clean(recwarn: Any, caplog: Any) -> None:
    assert list(recwarn) == [], f"unexpected warnings: {[str(w.message) for w in recwarn]}"
    asyncio_logs = [r.getMessage() for r in caplog.records if r.name == "asyncio"]
    assert asyncio_logs == [], f"unexpected asyncio loop errors: {asyncio_logs}"


async def _catch(awaitable: Any) -> BaseException:
    try:
        value = await awaitable
    except Exception as exc:
        return exc
    raise AssertionError(f"expected rejection but resolved with {value!r}")


async def _settle_ticks(count: int = 5) -> None:
    for _ in range(count):
        await asyncio.sleep(0)


def _core(core_id: str, order: Any, init: Any = None, with_init: bool = True) -> dict[str, Any]:
    meta = {"id": core_id, "role": "core", "order": order}
    if not with_init:
        return {"packageMeta": meta}
    return {"packageMeta": meta, "Init": init if init is not None else (lambda: _ObjElem())}


class _ObjElem:
    def __init__(self, on_start=None, on_exit=None) -> None:
        self._on_start = on_start
        self._on_exit = on_exit

    def start(self, ctx: Any) -> Any:
        if self._on_start is not None:
            return self._on_start(ctx)
        return None

    def aclose(self) -> Any:
        if self._on_exit is not None:
            return self._on_exit()
        return None


def test_l3_three_cores_second_init_fails_with_concurrent_close(recwarn: Any, caplog: Any) -> None:
    secret = "SECRET_TOKEN_init_fails_991"
    root = RuntimeError(secret)

    async def scenario() -> None:
        events: list[str] = []
        counts: dict[str, int] = {"A:s": 0, "A:x": 0, "B:s": 0, "B:x": 0, "C:s": 0, "C:x": 0}
        logger = CollectingLogger()
        gate = asyncio.get_running_loop().create_future()
        b_started = asyncio.get_running_loop().create_future()

        def mk(tag: str):
            def start(_ctx: Any) -> Any:
                counts[tag + ":s"] += 1
                events.append("enter:" + tag)

                async def body() -> None:
                    if tag == "B":
                        if not b_started.done():
                            b_started.set_result(None)
                        await gate
                        raise root

                return body() if tag == "B" else None

            def exit_hook() -> None:
                counts[tag + ":x"] += 1
                events.append("exit:" + tag)

            return mk_elem(start, exit_hook)

        def mk_elem(s_fn, x_fn):
            class E:
                def start(self, c: Any) -> Any:
                    return s_fn(c)

                def aclose(self) -> None:
                    x_fn()

            return E()

        cores = [
            {"packageMeta": {"id": "A", "role": "core", "order": 1}, "Init": lambda: mk("A")},
            {"packageMeta": {"id": "B", "role": "core", "order": 2}, "Init": lambda: mk("B")},
            {"packageMeta": {"id": "C", "role": "core", "order": 3}, "Init": lambda: mk("C")},
        ]
        k = KernelLifecycle(cores, logger)
        with loop_error_recorder() as loop_errors:
            start_flight = k.start({"appId": "l3"})
            await b_started
            close_flight = k.aclose()
            assert close_flight is k.aclose()
            assert not events.__contains__("exit:A")
            gate.set_result(None)
            err = await _catch(start_flight)
            await close_flight
            await k.aclose()
            await asyncio.sleep(0.02)
            assert loop_errors == []

        assert err is root, "start must rethrow original root error unchanged"
        assert events == ["enter:A", "enter:B", "exit:B", "exit:A"], events
        assert counts == {"A:s": 1, "A:x": 1, "B:s": 1, "B:x": 1, "C:s": 0, "C:x": 0}
        assert logger.records == [{
            "event": "DH_KDP_UNHANDLED",
            "stage": "init",
            "message": "A Core Init raised an unhandled error",
        }]
        _assert_no_secret_in_logs(logger.records, [secret])

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_start_during_init_suspended_close_gives_lifecycle_closing_without_log(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        events: list[str] = []
        logger = CollectingLogger()
        gate = asyncio.get_running_loop().create_future()
        entered = asyncio.get_running_loop().create_future()

        class SlowInit:
            async def start(self, _ctx: Any) -> None:
                events.append("A:start")
                entered.set_result(None)
                await gate
                events.append("A:finish")

            def aclose(self) -> None:
                events.append("A:exit")

        k = KernelLifecycle([
            {"packageMeta": {"id": "A", "role": "core", "order": 0}, "Init": SlowInit},
            _core("B", 1, lambda: _ObjElem(on_start=lambda _c: events.append("B:start"), on_exit=lambda: events.append("B:exit"))),
        ], logger)
        with loop_error_recorder() as loop_errors:
            s = k.start({"appId": "x"})
            await entered
            c = k.aclose()
            gate.set_result(None)
            err = await _catch(s)
            await c
            assert loop_errors == []
        assert isinstance(err, LifecycleClosingError)
        assert err.name == "LifecycleClosingError"
        assert str(err) == "The Domain App lifecycle is closing"
        assert logger.records == []
        assert events == ["A:start", "A:finish", "A:exit"]

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_aclose_sets_stopping_synchronously_and_returns_same_awaitable(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        events: list[str] = []
        holder: dict[str, Any] = {}
        late_entered: list[str] = []
        logger = CollectingLogger()

        class Inner:
            def start(self, _ctx: Any) -> None:
                late_entered.append("start")

            def aclose(self) -> None:
                late_entered.append("exit")

        hook_done = asyncio.get_running_loop().create_future()

        class Hook:
            def start(self, ctx: Any) -> None:
                events.append("A:start")
                holder["close1"] = holder["k"].aclose()
                # No await between aclose() call and these calls: phase must ALREADY be 'stopping'.
                holder["late_enter_flight"] = ctx["enter"](Inner(), "late-inner")
                holder["late_exec_flight"] = holder["k"].execute(lambda: late_entered.append("biz"))
                hook_done.set_result(None)

            def aclose(self) -> None:
                events.append("A:exit")

        k = KernelLifecycle([{"packageMeta": {"id": "A", "role": "core", "order": 0}, "Init": Hook}], logger)
        holder["k"] = k
        with loop_error_recorder() as loop_errors:
            s = k.start({"appId": "sync-phase"})
            await hook_done
            close1 = holder["close1"]
            assert close1 is holder["k"].aclose(), "repeated aclose must return the identical awaitable"
            e1 = await _catch(holder["late_enter_flight"])
            e2 = await _catch(holder["late_exec_flight"])
            start_err = await _catch(s)
            await close1
            assert loop_errors == []

        assert isinstance(e1, LifecycleClosingError)
        assert isinstance(e2, LifecycleClosingError)
        assert isinstance(start_err, LifecycleClosingError)
        assert late_entered == [], "enter/execute after synchronous aclose must not run user code"
        assert events == ["A:start", "A:exit"]
        assert logger.records == []

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_start_only_once_in_starting_running_and_stopped(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        k = KernelLifecycle([_core("kdp", 0)], CollectingLogger())
        first = k.start({"appId": "a"})
        # Second start while still 'starting' rejects immediately.
        err_during = await _catch(k.start({"appId": "b"}))
        assert err_during.name == "Error"
        assert str(err_during) == "Domain App lifecycle can only start once"
        await first
        err_running = await _catch(k.start({"appId": "c"}))
        assert err_running.name == "Error" and str(err_running) == "Domain App lifecycle can only start once"
        await k.aclose()
        err_stopped = await _catch(k.start({"appId": "d"}))
        assert err_stopped.name == "Error" and str(err_stopped) == "Domain App lifecycle can only start once"
        assert not isinstance(err_stopped, LifecycleClosingError)
        # run() a second time also rejects at start and never invokes business.
        ran = []
        err_run2 = await _catch(k.run({"appId": "e"}, lambda: ran.append(1)))
        assert str(err_run2) == "Domain App lifecycle can only start once" and ran == []

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_constructor_failure_unentered_vs_start_failure_entered(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        # (a) constructor throws: element never enters -> zero Exit for that package.
        exit_calls: list[str] = []

        class CtorBoom:
            def __init__(self) -> None:
                raise ValueError("ctor failure")

        class NeverExits:
            def start(self, _ctx: Any) -> None:
                raise AssertionError("must not be constructed after failure")

            def aclose(self) -> None:
                exit_calls.append("unreachable")

        logger_a = CollectingLogger()
        ka = KernelLifecycle([
            _core("ok", 0, lambda: _ObjElem(on_exit=lambda: exit_calls.append("ok:exit"))),
            {"packageMeta": {"id": "badctor", "role": "core", "order": 1}, "Init": CtorBoom},
            {"packageMeta": {"id": "after", "role": "core", "order": 2}, "Init": NeverExits},
        ], logger_a)
        err_a = await _catch(ka.start({"appId": "a"}))
        assert isinstance(err_a, ValueError) and str(err_a) == "ctor failure"
        assert exit_calls == ["ok:exit"]
        assert [r["stage"] for r in logger_a.records] == ["init"]

        # (b) start throws: element was pushed to entered before start -> receives Exit.
        events: list[str] = []

        class StartBoom:
            def start(self, _ctx: Any) -> None:
                events.append("bad:start")
                raise ValueError("start failure")

            def aclose(self) -> None:
                events.append("bad:exit")

        kb = KernelLifecycle([
            _core("ok", 0, lambda: _ObjElem(on_start=lambda _c: events.append("ok:start"), on_exit=lambda: events.append("ok:exit"))),
            {"packageMeta": {"id": "badstart", "role": "core", "order": 1}, "Init": StartBoom},
        ], CollectingLogger())
        err_b = await _catch(kb.start({"appId": "b"}))
        assert isinstance(err_b, ValueError) and str(err_b) == "start failure"
        assert events == ["ok:start", "bad:start", "bad:exit", "ok:exit"]

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_exit_failures_log_exact_keys_and_continue_without_secrets(recwarn: Any, caplog: Any) -> None:
    secrets = ["password=hunter2", "sk-live-exit-999", "credential-exit-777"]

    async def scenario() -> None:
        logger = CollectingLogger()
        exit_order: list[str] = []

        def mk(tag: str, msg: str):
            def exit_hook() -> None:
                exit_order.append(tag)
                raise RuntimeError(msg)

            return lambda: _ObjElem(on_exit=exit_hook)

        cores = [
            _core("kdp", 0, mk("kdp", secrets[0])),
            _core("sdk", 1, mk("sdk", secrets[1])),
            _core("biz", 2, mk("biz", secrets[2])),
        ]
        k = KernelLifecycle(cores, logger)
        await k.start({"appId": "exit"})
        await k.aclose()
        assert exit_order == ["biz", "sdk", "kdp"]
        assert len(logger.records) == 3
        for idx, tag in zip((2, 1, 0), ("biz", "sdk", "kdp")):
            rec = next(r for r in logger.records if r["entryIndex"] == idx)
            assert set(rec) == {"event", "stage", "message", "componentId", "entryIndex", "reasonCode"}
            assert rec == {
                "event": "DH_KDP_EXIT_FAILED",
                "stage": "exit",
                "message": "An Exit Hook failed; continuing cleanup",
                "componentId": tag,
                "entryIndex": idx,
                "reasonCode": "EXIT_HOOK_FAILED",
            }
        assert [r["componentId"] for r in logger.records] == ["biz", "sdk", "kdp"]
        _assert_no_secret_in_logs(logger.records, secrets)

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_dispose_dedup_is_by_identity_not_equality(recwarn: Any, caplog: Any) -> None:
    class AlwaysEqualElem:
        def __init__(self, tag: str, sink: list[str]) -> None:
            self.tag = tag
            self.sink = sink

        def __eq__(self, other: object) -> bool:
            return isinstance(other, AlwaysEqualElem)

        def __hash__(self) -> int:
            return 1

        def start(self, _ctx: Any) -> None:
            self.sink.append("start:" + self.tag)

        def aclose(self) -> None:
            self.sink.append("exit:" + self.tag)

    async def scenario() -> None:
        sink: list[str] = []

        class Parent:
            def start(self, ctx: Any) -> Any:
                async def body() -> None:
                    e1 = AlwaysEqualElem("one", sink)
                    e2 = AlwaysEqualElem("two", sink)
                    await ctx["enter"](e1, "first")
                    await ctx["enter"](e2, "second")
                    await ctx["enter"](e1, "third-again")

                return body()

            def aclose(self) -> None:
                sink.append("exit:parent")

        k = KernelLifecycle([{"packageMeta": {"id": "p", "role": "core", "order": 0}, "Init": Parent}], CollectingLogger())
        await k.start({"appId": "eq"})
        await k.aclose()
        assert sink.count("exit:one") == 1, "same instance entered twice must dispose once"
        assert sink.count("exit:two") == 1, "distinct but __eq__-equal instances must EACH dispose"
        assert sink.count("exit:parent") == 1
        # Reverse stack: third-again(el1) -> el1 disposed once; second(el2) -> exit:two; first(el1) skipped; parent.
        assert sink == ["start:one", "start:two", "start:one", "exit:one", "exit:two", "exit:parent"]

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_optional_aclose_variants_and_non_callable_hook(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        events: list[str] = []
        logger = CollectingLogger()

        class MissingHook:
            def start(self, _ctx: Any) -> None:
                events.append("start:missing")

        class NoneHook:
            aclose = None

            def start(self, _ctx: Any) -> None:
                events.append("start:none")

        class UndefinedHook:
            aclose = UNDEFINED

            def start(self, _ctx: Any) -> None:
                events.append("start:undef")

        class BadHook:
            aclose = 123

            def start(self, _ctx: Any) -> None:
                events.append("start:bad")

        class GoodAsync:
            def start(self, _ctx: Any) -> None:
                events.append("start:good")

            async def aclose(self) -> None:
                await asyncio.sleep(0)
                events.append("exit:good")

        elems = [MissingHook(), NoneHook(), UndefinedHook(), BadHook(), GoodAsync()]

        class Parent:
            async def start(self, ctx: Any) -> None:
                for i, el in enumerate(elems):
                    await ctx["enter"](el, f"c{i}")

            def aclose(self) -> None:
                events.append("exit:parent")

        k = KernelLifecycle([{"packageMeta": {"id": "p", "role": "core", "order": 0}, "Init": Parent}], logger)
        await k.start({"appId": "opt"})
        await k.aclose()
        exits = [e for e in events if e.startswith("exit:")]
        assert exits == ["exit:good", "exit:parent"]
        assert len(logger.records) == 1
        failed_log = logger.records[0]
        assert failed_log["componentId"] == "c3" and failed_log["entryIndex"] == 4
        assert failed_log["reasonCode"] == "EXIT_HOOK_FAILED"

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_late_enter_rejected_in_running_and_inside_exit_hook(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        saved: dict[str, Any] = {}
        late_marks: list[str] = []
        late_elem = _ObjElem(on_start=lambda _c: late_marks.append("s"), on_exit=lambda: late_marks.append("x"))

        class ElemA:
            def start(self, ctx: Any) -> None:
                saved["enter"] = ctx["enter"]

            def aclose(self) -> None:
                # During Exit hook, phase is 'stopping' -> enter must reject and not enter stack.
                saved["reentrant_enter"] = saved["enter"](late_elem, "reentrant")

        k = KernelLifecycle([_core("a", 0, ElemA)], CollectingLogger())
        await k.start({"appId": "late"})
        e_running = await _catch(saved["enter"](late_elem, "while-running"))
        assert isinstance(e_running, LifecycleClosingError)
        await k.aclose()
        e_reentrant = await _catch(saved["reentrant_enter"])
        assert isinstance(e_reentrant, LifecycleClosingError)
        e_stopped = await _catch(saved["enter"](late_elem, "after-stop"))
        assert isinstance(e_stopped, LifecycleClosingError)
        assert late_marks == []

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_unawaited_child_enter_still_drained_by_close_barrier(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        events: list[str] = []
        gate = asyncio.get_running_loop().create_future()
        child_started = asyncio.get_running_loop().create_future()

        class Child:
            async def start(self, _ctx: Any) -> None:
                events.append("child:start")
                child_started.set_result(None)
                await gate
                events.append("child:done")

            def aclose(self) -> None:
                events.append("child:exit")

        class Parent:
            def start(self, ctx: Any) -> None:
                events.append("parent:start")
                # Spawn child enter without awaiting it (TS `void ctx.enter(child)`).
                ctx["enter"](Child(), "child")

            def aclose(self) -> None:
                events.append("parent:exit")

        k = KernelLifecycle([
            _core("parent", 0, Parent),
        ], CollectingLogger())
        with loop_error_recorder() as loop_errors:
            await k.start({"appId": "pending"})
            await child_started
            closed = [False]
            close_f = k.aclose()

            async def watch_close() -> None:
                await close_f
                closed[0] = True

            closer = asyncio.get_running_loop().create_task(watch_close())
            await asyncio.sleep(0.02)
            assert closed[0] is False, "close must wait unawaited in-flight child Init in pending set"
            assert "child:exit" not in events
            gate.set_result(None)
            await closer
            assert loop_errors == []

        assert events == ["parent:start", "child:start", "child:done", "child:exit", "parent:exit"]

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_concurrent_execute_errors_and_falsy_values_pass_through(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        logger = CollectingLogger()
        k = KernelLifecycle([_core("kdp", 0)], logger)
        await k.start({"appId": "biz"})
        roots = [RuntimeError("sk-live-e1"), ValueError("sk-live-e2"), KeyError("sk-live-e3")]
        awaitables = [
            k.execute(lambda i=i: _raise(roots[i])) for i in range(3)
        ] + [
            k.execute(lambda: 0),
            k.execute(lambda: False),
            k.execute(lambda: ""),
            k.execute(lambda: None),
        ]
        results = await asyncio.gather(*[_capture_one(a) for a in awaitables])
        assert results[0] == ("throw", roots[0]) and results[0][1] is roots[0]
        assert results[1][1] is roots[1] and results[2][1] is roots[2]
        assert results[3] == ("return", 0) and results[3][1] == 0 and not isinstance(results[3][1], bool)
        assert results[4] == ("return", False) and results[4][1] is False
        assert results[5] == ("return", "")
        assert results[6] == ("return", None)
        biz_logs = [r for r in logger.records if r["stage"] == "business"]
        assert len(biz_logs) == 3
        for rec in biz_logs:
            assert rec == {
                "event": "DH_KDP_UNHANDLED",
                "stage": "business",
                "message": "An unhandled business execution error reached KDP",
            }
            assert set(rec) == {"event", "stage", "message"}
        _assert_no_secret_in_logs(biz_logs)
        await k.aclose()

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def _raise(exc: BaseException) -> Any:
    raise exc


async def _capture_one(awaitable: Any) -> tuple[str, Any]:
    try:
        return ("return", await awaitable)
    except Exception as exc:
        return ("throw", exc)


def test_execute_preserves_six_state_and_independent_error_channels(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        logger = CollectingLogger()
        k = KernelLifecycle([], logger)
        await k.start({"appId": "states"})
        assert await k.execute(lambda: UNDEFINED) is UNDEFINED
        assert await k.execute(lambda: ORACLE_UNDEFINED) is ORACLE_UNDEFINED
        neg_zero = await k.execute(lambda: -0.0)
        assert neg_zero == 0 and math.copysign(1, neg_zero) == -1

        payloads = [
            {"status": "COMPLETE", "value": 1},
            {"status": "REJECT", "reason": {"code": "NO", "message": "no"}},
            {"status": "ASK", "reason": {"code": "ASK", "message": "why"}},
            {"status": "WAIT", "reason": {"code": "WAIT", "message": "later"}},
            {"status": "UNKNOWN", "reason": {"code": "NOT_KNOWN", "message": "?" }},
            {"status": "FAILED", "reason": {"code": "BAD", "message": "bad"}},
            {"durableReplyId": "dr-1", "text": "reply"},  # independent DurableReply-like channel
        ]
        for p in payloads:
            got = await k.execute(lambda p=p: p)
            assert got is p, "execute must return original object without unwrapping or rewriting"
        assert logger.records == []
        await k.aclose()

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_run_error_paths_and_cleanup_before_propagation(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        # Business error inside run: Exit completes BEFORE caller catches run rejection.
        seq: list[str] = []
        logger = CollectingLogger()

        class L:
            def error(self, record: dict) -> None:
                seq.append("log:" + record["stage"])

        class E:
            def start(self, _ctx: Any) -> None:
                seq.append("init")

            def aclose(self) -> None:
                seq.append("exit")

        root = RuntimeError("run business root")
        k = KernelLifecycle([_core("k", 0, E)], L())
        err = await _catch(k.run({"appId": "r"}, lambda: _raise(root)))
        assert err is root
        assert seq == ["init", "log:business", "exit"], seq

        # Init failure inside run: business skipped, cleanup done before caller sees error.
        seq2: list[str] = []

        class BadInit:
            def start(self, _ctx: Any) -> None:
                seq2.append("bad:init")
                raise ValueError("init root")

            def aclose(self) -> None:
                seq2.append("bad:exit")

        k2 = KernelLifecycle([_core("bad", 0, BadInit)], CollectingLogger())
        err2 = await _catch(k2.run({"appId": "r2"}, lambda: seq2.append("biz")))
        assert isinstance(err2, ValueError) and str(err2) == "init root"
        assert seq2 == ["bad:init", "bad:exit"], seq2

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_async_context_manager_releases_reverse_and_propagates_body_error(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        events: list[str] = []

        def make(tag: str):
            return lambda: _ObjElem(
                on_start=lambda _c, tag=tag: events.append("in:" + tag),
                on_exit=lambda tag=tag: events.append("out:" + tag),
            )

        cores = [_core("a", 0, make("a")), _core("b", 1, make("b"))]
        k = KernelLifecycle(cores, CollectingLogger())
        async with k as app:
            await app.start({"appId": "ctx"})
        assert events == ["in:a", "in:b", "out:b", "out:a"]
        await k.aclose()
        assert events == ["in:a", "in:b", "out:b", "out:a"]

        # Body exception is not swallowed by __aexit__; cleanup still runs in reverse.
        body_error = ValueError("body failure secret-marker-free")
        k2 = KernelLifecycle([_core("a", 0, make("a")), _core("b", 1, make("b"))], CollectingLogger())
        events.clear()
        try:
            async with k2 as app:
                await app.start({"appId": "ctx2"})
                raise body_error
        except ValueError as exc:
            assert exc is body_error
        else:
            raise AssertionError("body exception must propagate out of async with")
        assert events == ["in:a", "in:b", "out:b", "out:a"]

        # async with without start does zero Exit hooks and leaves kernel closed.
        k3 = KernelLifecycle(cores, CollectingLogger())
        events.clear()
        async with k3:
            pass_check = True
        assert events == [] and pass_check is True
        err = await _catch(k3.execute(lambda: 1))
        assert isinstance(err, LifecycleClosingError)

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_logger_failure_modes_never_mask_or_block_or_warn(recwarn: Any, caplog: Any) -> None:
    caplog.set_level(logging.ERROR)

    async def scenario() -> None:
        for mode in ("sync_throw", "async_reject", "rejected_future", "hanging_future"):
            calls: list[str] = []
            exits: list[str] = []
            loop_ref = asyncio.get_running_loop()

            class FaultLogger:
                def error(self, record: dict) -> Any:
                    calls.append(record["stage"])
                    if mode == "sync_throw":
                        raise RuntimeError("logger boom secret")
                    if mode == "async_reject":
                        async def fail():
                            await asyncio.sleep(0)
                            raise RuntimeError("logger async secret")
                        return fail()
                    if mode == "rejected_future":
                        fut = loop_ref.create_future()
                        fut.set_exception(RuntimeError("logger future secret"))
                        return fut
                    return loop_ref.create_future()

            def elem_exit(tag: str):
                def run() -> None:
                    exits.append(tag)
                    if tag == "b":
                        raise RuntimeError("exit secret detail")
                return run

            primary = RuntimeError("primary root secret")
            cores = [
                _core("a", 0, lambda: _ObjElem(on_exit=elem_exit("a"))),
                _core("b", 1, lambda: _ObjElem(on_exit=elem_exit("b"))),
            ]
            k = KernelLifecycle(cores, FaultLogger())
            with loop_error_recorder() as loop_errors:
                err = await _catch(k.run({"appId": "log"}, lambda: _raise(primary)))
                await asyncio.sleep(0.03)
                gc.collect()
                await asyncio.sleep(0.01)
                assert loop_errors == [], f"{mode}: loop errors {loop_errors}"

            assert err is primary, f"{mode}: primary error masked by {err!r}"
            assert exits == ["b", "a"], f"{mode}: cleanup order wrong: {exits}"
            assert calls.count("business") == 1 and calls.count("exit") == 1, f"{mode}: {calls}"

    asyncio.run(scenario())
    assert list(recwarn) == [], [str(w.message) for w in recwarn]
    assert [r.getMessage() for r in caplog.records if r.name == "asyncio"] == []


@dataclass(frozen=True)
class FrozenMeta:
    id: str
    role: str
    order: float


@dataclass(frozen=True)
class FrozenCore:
    packageMeta: FrozenMeta
    Init: Any = None


def test_dataclass_packages_order_sort_and_init_factory_alias(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        order_seen: list[str] = []
        cores_list = [
            FrozenCore(FrozenMeta("last", "core", 5.5), lambda: _ObjElem(on_start=lambda _c: order_seen.append("last"))),
            {"packageMeta": FrozenMeta("first", "core", -1.5), "init_factory": lambda: _ObjElem(on_start=lambda _c: order_seen.append("first"))},
            # HYG2：``Init: None`` 现在是显式 JSON null（构造期 TypeError），无 Init 的 core
            # 改用「键缺失」的 dict 形态表达（对齐 TS `core.Init === undefined`）。
            {"packageMeta": {"id": "none", "role": "core", "order": 0}},
            {"packageMeta": {"id": "undef", "role": "core", "order": 1}, "Init": UNDEFINED},
            FrozenCore(FrozenMeta("mid", "core", 2.0), lambda: _ObjElem(on_start=lambda _c: order_seen.append("mid"))),
        ]
        def mid(c):
            m = c["packageMeta"] if isinstance(c, dict) else c.packageMeta
            return m["id"] if isinstance(m, dict) else m.id

        before_ids = [mid(c) for c in cores_list]
        k = KernelLifecycle(cores_list, CollectingLogger())
        await k.start({"appId": "forms"})
        after_ids = [mid(c) for c in cores_list]
        assert order_seen == ["first", "mid", "last"]
        assert before_ids == after_ids, "input cores list must not be reordered in place"
        await k.aclose()

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_component_id_boundaries_and_fallbacks(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        ids = ["a", "x" * 100, "A.b-c_1", "", "x" * 101, "a\n", "a b", "中文", "a/b"]
        logger = CollectingLogger()

        def make_child(idx: int):
            class Child:
                def start(self, _c: Any) -> None:
                    return None

                def aclose(self) -> None:
                    raise ValueError("exit secret")

            return Child()

        children = [make_child(i) for i in range(len(ids))]

        # Also a class whose __name__ itself fails the ASCII id regex.
        NonAsciiClass = type("组件名", (), {
            "start": lambda self, _c: None,
            "aclose": lambda self: (_ for _ in ()).throw(ValueError("x")),
        })

        class Parent:
            async def start(self, c: Any) -> None:
                for el, cid in zip(children, ids):
                    await c["enter"](el, cid)
                await c["enter"](NonAsciiClass(), UNDEFINED)

            def aclose(self) -> None:
                pass_noop()

        def pass_noop() -> None:
            return None

        k = KernelLifecycle([_core("p", 0, Parent)], logger)
        await k.start({"appId": "cid"})
        await k.aclose()
        by_idx = {int(r["entryIndex"]): r["componentId"] for r in logger.records}
        # Parent entered at index 0; children at indices 1..len(ids); NonAsciiClass at len(ids)+1.
        assert by_idx[1] == "a"
        assert by_idx[2] == "x" * 100
        assert by_idx[3] == "A.b-c_1"
        for entry_idx in range(4, len(ids) + 1):
            assert by_idx[entry_idx] == "unknown-component"
        assert by_idx[len(ids) + 1] == "unknown-component"
        _assert_no_secret_in_logs(logger.records)

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_concurrent_close_waits_multiple_businesses_with_one_failure(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        logger = CollectingLogger()
        g1 = asyncio.get_running_loop().create_future()
        g2 = asyncio.get_running_loop().create_future()
        events: list[str] = []

        k = KernelLifecycle([_core("k", 0, lambda: _ObjElem(
            on_start=lambda _c: events.append("init"),
            on_exit=lambda: events.append("exit"),
        ))], logger)
        await k.start({"appId": "multi"})

        async def slow_ok():
            await g1
            events.append("ok:end")
            return "done"

        async def slow_bad():
            await g2
            events.append("bad:end")
            raise RuntimeError("biz secret failure")

        t1 = asyncio.get_running_loop().create_task(_capture_one(k.execute(slow_ok)))
        t2 = asyncio.get_running_loop().create_task(_capture_one(k.execute(slow_bad)))
        # Let both execute bodies register synchronously (execute prefix is synchronous at call site).
        close_f = k.aclose()
        closed = [False]

        async def watch():
            await close_f
            closed[0] = True

        w = asyncio.get_running_loop().create_task(watch())
        await _settle_ticks()
        assert "exit" not in events
        g2.set_result(None)
        k2, e2 = await t2
        assert k2 == "throw"
        assert closed[0] is False, "close must still wait the other business after one fails"
        assert "exit" not in events
        g1.set_result(None)
        k1, v1 = await t1
        assert (k1, v1) == ("return", "done")
        await w
        assert events[-1] == "exit" and events.count("exit") == 1
        assert [r["stage"] for r in logger.records] == ["business"]
        _assert_no_secret_in_logs(logger.records)

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)


def test_context_spread_preserves_extra_fields_and_overwrites_spoofed_enter(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        seen: dict[str, Any] = {}

        class Init:
            def start(self, ctx: Any) -> None:
                seen["appId"] = ctx["appId"]
                seen["owner"] = ctx["owner"]
                seen["enterCallable"] = callable(ctx["enter"])
                ctx["appId"] = "mutated-in-init"

            def aclose(self) -> None:
                return None

        original = {"appId": "orig", "owner": "u-1", "enter": "spoofed-string"}
        k = KernelLifecycle([_core("k", 0, Init)], CollectingLogger())
        await k.start(original)
        assert seen == {"appId": "orig", "owner": "u-1", "enterCallable": True}
        assert original == {"appId": "orig", "owner": "u-1", "enter": "spoofed-string"}, "start must shallow-copy context"
        await k.aclose()

    asyncio.run(scenario())
    _assert_clean(recwarn, caplog)
