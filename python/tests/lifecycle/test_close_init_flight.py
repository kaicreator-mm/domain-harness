"""VAL-B01-1（#1986）：``_close_entered`` 必须**等待 ``_init_flight`` 收敛**后才排空 ``_pending``
并进入 Exit 阶段——现有参照/行为测试在「只排空 ``_pending``」的弱化实现下仍全绿，本文件单独
区分这两种实现（对齐 ``kernel-lifecycle.ts`` ``closeEntered`` 的
``await this.initFlight?.then(() => undefined, () => undefined)`` 语义）。

可观察差异场景（读 ``_kernel.py`` 的 ``_close_entered`` 与 ``_Flight`` 推导）：B 的 start 体在
fail-gate 后**先 release done-gate 再抛错**，测试在 done-gate 上恢复——此刻 B 的 enter future
已完成（``_on_pending_done`` 已把它清出 ``_pending`` 或即将清出）、``_start_cores`` 尚未恢复
（init-flight 未收敛，挂起等待 ``_start_cores`` 的下一个 ``ensureStarting()`` 抛
``LifecycleClosingError``）。

- 真实现：close 先 ``await self._init_flight``；init-flight 收敛时 ``_start_guard``（先于 close
  注册的等待者）先记 ``DH_KDP_UNHANDLED``(init) 日志，Exit trace 落在日志**之后**；
- 弱化实现（删掉那一行 await、只排空 ``_pending``）：``_pending`` 已空，close 在窗口内直接进入
  Exit，exit trace 落在 ``_start_cores`` 恢复与 UNHANDLED 日志**之前**——本用例失败。

场景同时钉住：C 从未被进入（close 后 init 中止于 ``ensureStarting``）、start 以**原异常对象**
结束、关闭屏障共享同一退出 awaitable、零警告与零事件循环异常上报。
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from domain_harness.lifecycle import KernelLifecycle

from .helpers import loop_error_recorder

SECRET = "SECRET_TOKEN_init_flight_window_42"


class _SeqRecorder:
    """trace 与 log 记入同一条事件时间线（对应 oracle 观察里 trace/log 的统一 events 序列）。"""

    def __init__(self) -> None:
        self.events: list[tuple[str, Any]] = []
        self.fx: dict[str, int] = {}

    def trace(self, label: str) -> None:
        self.events.append(("trace", label))

    def effect(self, name: str) -> None:
        self.fx[name] = self.fx.get(name, 0) + 1

    def log(self, record: dict[str, Any]) -> None:
        self.events.append(("log", dict(record)))


class _SeqLogger:
    def __init__(self, rec: _SeqRecorder) -> None:
        self._rec = rec

    def error(self, record: dict[str, Any]) -> None:
        self._rec.log(record)


def _core(rec: _SeqRecorder, core_id: str, order: int, *, start: Any = None) -> dict[str, Any]:
    def default_start(_ctx: Any) -> None:
        rec.trace("start:" + core_id)
        rec.effect(core_id + ":start")
        return None

    def default_exit() -> None:
        rec.trace("exit:" + core_id)
        rec.effect(core_id + ":exit")
        return None

    class Init:
        def start(self, ctx: Any) -> Any:
            self._ctx = ctx
            return start(ctx) if start is not None else default_start(ctx)

    Init.aclose = staticmethod(default_exit)  # type: ignore[attr-defined]
    return {"packageMeta": {"id": core_id, "role": "core", "order": order}, "Init": Init}


def test_close_waits_for_init_flight_settlement_before_exits(recwarn: Any, caplog: Any) -> None:
    async def scenario() -> None:
        rec = _SeqRecorder()
        root = RuntimeError(SECRET)
        loop = asyncio.get_running_loop()
        entered_b = loop.create_future()
        fail_gate = loop.create_future()
        done_b = loop.create_future()

        async def b_body() -> None:
            await fail_gate
            rec.trace("about-to-fail:B")
            done_b.set_result(None)  # 先放开测试，异常在其后才从 B 的 enter future 冒出
            raise root

        def b_start(_ctx: Any) -> Any:
            rec.trace("start:B")
            rec.effect("B:start")
            entered_b.set_result(None)
            return b_body()

        cores = [
            _core(rec, "A", 0),
            _core(rec, "B", 1, start=b_start),
            _core(rec, "C", 2),
        ]
        k = KernelLifecycle(cores, _SeqLogger(rec))
        with loop_error_recorder() as loop_errors:
            start_task = loop.create_task(_catch(k.start({"appId": "val-b01-1"})))
            await entered_b
            fail_gate.set_result(None)
            await done_b  # 测试恰在「B 的 enter future 已完成、_start_cores 未恢复」的窗口内恢复
            close_flight = k.aclose()
            assert close_flight is k.aclose(), "aclose must return the shared exit awaitable"
            rec.trace("aclose-called")
            await close_flight
            err = await start_task
            await k.aclose()
            await asyncio.sleep(0.02)
            assert loop_errors == [], f"unexpected loop exception reports: {loop_errors}"

        assert err is root, (
            f"start must rethrow the original init error object unchanged, got {err!r}"
        )
        assert rec.events == [
            ("trace", "start:A"),
            ("trace", "start:B"),
            ("trace", "about-to-fail:B"),
            ("trace", "aclose-called"),
            ("log", {
                "event": "DH_KDP_UNHANDLED",
                "stage": "init",
                "message": "A Core Init raised an unhandled error",
            }),
            ("trace", "exit:B"),
            ("trace", "exit:A"),
        ], f"close must wait for init-flight settlement (guard logs before exits): {rec.events!r}"
        # C 从未被进入：close 之后 init 中止于 ensureStarting，嵌套 block 不产生 C 的任何事件。
        assert rec.fx == {"A:start": 1, "B:start": 1, "A:exit": 1, "B:exit": 1}, rec.fx
        # UNHANDLED 日志只写公共消息，不得携带底层错误文本。
        log_blob = json.dumps([p for kind, p in rec.events if kind == "log"], ensure_ascii=False)
        assert SECRET not in log_blob, f"init error message leaked into logs: {log_blob}"

    asyncio.run(scenario())
    assert list(recwarn) == [], f"unexpected warnings: {[str(w.message) for w in recwarn]}"
    asyncio_logs = [r.getMessage() for r in caplog.records if r.name == "asyncio"]
    assert asyncio_logs == [], f"unexpected asyncio loop errors: {asyncio_logs}"


async def _catch(awaitable: Any) -> BaseException:
    try:
        value = await awaitable
    except Exception as exc:
        return exc
    raise AssertionError(f"expected rejection but resolved with {value!r}")
