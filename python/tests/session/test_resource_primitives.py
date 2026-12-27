"""资源原语单元测试（账本/票据/接纳边界/时钟含注入 now/safe_detail）。

时钟用例驱动注入的 ``now``（Python 特有测试接缝），覆盖真实时间流逝敏感的语义：
published wait 暂停 active、active 恢复、wall 不暂停、结算窗口不重置等。
"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.session._resource import (
    EVENT_SCAN_WORK,
    LocalWorkQuota,
    ResourceTicket,
    WorkflowClock,
    WorkflowResourceLedger,
    frame_scan_work,
    install_admission_boundary,
    knowledge_scan_work,
    lease_scan_work,
)
from domain_harness.session._node import safe_detail

LIMITS = {
    "maxWork": 100, "maxEvents": 4, "maxActiveScopes": 2,
    "model": {"maxCalls": 2, "maxRetries": 1, "maxOutputTokens": 10},
}
CHARGE = {
    "calls": 3, "steps": 4, "work": 100, "events": 4, "activeScopes": 2,
    "modelCalls": 1, "modelRetries": 1, "outputTokens": 10, "terminalReads": 2,
}


def test_scan_charge_constants_and_bounds() -> None:
    assert EVENT_SCAN_WORK == 33024
    assert frame_scan_work(4096) == 16385
    assert knowledge_scan_work(4096) == 65537
    assert lease_scan_work(2048) == 8193
    for call, bad in ((frame_scan_work, 4097), (knowledge_scan_work, -1), (lease_scan_work, 2049)):
        with pytest.raises(ValueError, match="Invalid .* scan bound"):
            call(bad)


@pytest.mark.parametrize(
    "name, calls, steps, bound, code",
    [
        ("calls", 2, 4, LIMITS, "WORKFLOW_CALL_BUDGET"),
        ("steps", 3, 3, LIMITS, "WORKFLOW_STEP_BUDGET"),
        ("work", 3, 4, {**LIMITS, "maxWork": 99}, "WORKFLOW_WORK_BUDGET"),
        ("events", 3, 4, {**LIMITS, "maxEvents": 3}, "WORKFLOW_EVENT_BUDGET"),
        ("activeScopes", 3, 4, {**LIMITS, "maxActiveScopes": 1}, "WORKFLOW_ACTIVE_SCOPE_LIMIT"),
        ("modelCalls", 3, 4, {**LIMITS, "model": {**LIMITS["model"], "maxCalls": 0}}, "WORKFLOW_MODEL_CALL_BUDGET"),
        ("modelRetries", 3, 4, {**LIMITS, "model": {**LIMITS["model"], "maxRetries": 0}}, "WORKFLOW_MODEL_RETRY_BUDGET"),
        ("outputTokens", 3, 4, {**LIMITS, "model": {**LIMITS["model"], "maxOutputTokens": 9}}, "WORKFLOW_MODEL_TOKEN_BUDGET"),
    ],
    ids=["calls", "steps", "work", "events", "scopes", "model-calls", "model-retries", "tokens"],
)
def test_reserve_atomic_one_shot_denials(name: str, calls: int, steps: int, bound: Any, code: str) -> None:
    ledger = WorkflowResourceLedger(calls, steps, bound)
    before = ledger.remaining()
    admission = ledger.reserve(object(), CHARGE)
    assert admission == {"ok": False, "code": code}
    assert ledger.remaining() == before, "拒绝不得扣账"


def test_exact_reservation_ticket_owner_scoped_and_close_releases_only_activity() -> None:
    ledger = WorkflowResourceLedger(3, 4, LIMITS)
    owner = object()
    admission = ledger.reserve(owner, CHARGE)
    assert admission["ok"] is True
    ticket: ResourceTicket = admission["ticket"]
    assert ledger.remaining() == {"calls": 0, "steps": 0, "work": 0, "events": 0, "activeScopes": 0, "modelCalls": 1, "modelRetries": 0}
    assert ticket.event(object()) is False  # 非拥有者
    assert ticket.terminal_read(object()) is False
    assert ticket.close(object()) is False
    for _ in range(4):
        assert ticket.event(owner) is True
    assert ticket.event(owner) is False
    assert ticket.terminal_read(owner) is True
    assert ticket.terminal_read(owner) is True
    assert ticket.terminal_read(owner) is False
    assert ticket.close(owner) is True
    assert ticket.close(owner) is False
    assert ticket.event(owner) is False
    assert ledger.remaining()["activeScopes"] == 2  # 关闭只返还活动占位，不返还累计额度


def test_local_chain_ancestor_cap_and_foreign_quota() -> None:
    ledger = WorkflowResourceLedger(10, 10, LIMITS)
    owner = object()
    parent = ledger.local(6)
    left = ledger.local(10, parent)
    right = ledger.local(10, parent)
    other = ledger.local(30)
    assert ledger.reserve(owner, {"calls": 1, "steps": 1, "work": 4}, left)["ok"] is True
    assert ledger.local_remaining(right) == 2  # 祖先余额 6-4=2
    before = ledger.remaining()
    assert ledger.reserve(owner, {"calls": 1, "steps": 1, "work": 3}, right) == {"ok": False, "code": "WORKFLOW_LOCAL_WORK_BUDGET"}
    assert ledger.remaining() == before
    assert ledger.local_remaining(right) == 2
    assert ledger.reserve(owner, {"calls": 1, "steps": 1, "work": 2}, right)["ok"] is True
    assert ledger.local_remaining(parent) == 0
    assert ledger.local_remaining(other) == 30
    with pytest.raises(ValueError, match="Foreign local work quota"):
        foreign_ledger = WorkflowResourceLedger(10, 10, LIMITS)
        foreign_ledger.local_remaining(left)
    with pytest.raises(ValueError, match="Invalid local work quota"):
        ledger.local(2, LocalWorkQuota())  # 外来父配额


def test_prepaid_local_debits_only_the_new_balance() -> None:
    ledger = WorkflowResourceLedger(10, 10, LIMITS)
    parent = ledger.local(10)
    child = ledger.prepaid_local(10, 4, parent)
    assert ledger.local_remaining(child) == min(ledger.remaining()["work"], 10 - 4)
    assert ledger.local_remaining(parent) == 10  # 祖先未重复扣
    with pytest.raises(ValueError, match="Invalid prepaid scope work"):
        ledger.prepaid_local(3, 4, parent)


def test_invalid_ledger_inputs_reject_without_debit() -> None:
    ledger = WorkflowResourceLedger(3, 4, LIMITS)
    other = WorkflowResourceLedger(3, 4, LIMITS)
    before = ledger.remaining()
    owner = object()
    for bad_work in (float("nan"), float("inf"), -1, 0.5, 2**53):
        assert ledger.reserve(owner, {"calls": 0, "steps": 0, "work": bad_work}) == {"ok": False, "code": "WORKFLOW_INVALID_LIMIT"}
    assert ledger.reserve(owner, {"calls": 0, "steps": 0}, other.local(2)) == {"ok": False, "code": "WORKFLOW_INVALID_LIMIT"}
    assert ledger.reserve(owner, {"calls": 1, "steps": 1, "terminalReads": 2}) == {"ok": False, "code": "WORKFLOW_INVALID_LIMIT"}
    assert ledger.remaining() == before
    legacy = WorkflowResourceLedger(2**53 - 1, 4)
    assert legacy.reserve(owner, {"calls": 1, "steps": 1})["ok"] is True
    assert legacy.remaining()["calls"] == 2**53 - 2
    assert legacy.reserve(owner, {"calls": 1, "steps": 1, "work": 1})["ok"] is False  # 非 managed 带 managed 维度
    for bad_limits in (
        {**LIMITS, "maxEvents": 65537}, {**LIMITS, "maxActiveScopes": 4097}, {**LIMITS, "maxWork": 2**31},
        {**LIMITS, "model": {**LIMITS["model"], "maxReservedTokens": 20}},
    ):
        bad = WorkflowResourceLedger(3, 4, bad_limits)
        assert bad.reserve(owner, {"calls": 0, "steps": 0}) == {"ok": False, "code": "WORKFLOW_INVALID_LIMIT"}


def test_model_call_charge_requires_single_call_with_positive_token_bound() -> None:
    ledger = WorkflowResourceLedger(5, 5, LIMITS)
    owner = object()
    assert ledger.reserve(owner, {"calls": 1, "steps": 1, "modelCalls": 1, "outputTokens": 0}) == {
        "ok": False, "code": "WORKFLOW_INVALID_LIMIT",
    }
    assert ledger.reserve(owner, {"calls": 1, "steps": 1, "modelCalls": 1, "modelRetries": 1, "outputTokens": 5})["ok"] is True


def test_admission_boundary_runs_before_debit_and_reentry_denied() -> None:
    ledger = WorkflowResourceLedger(5, 5, LIMITS)
    owner = object()
    seen: list[dict] = []

    def boundary(charge: dict, local: Any) -> Any:
        seen.append(dict(charge))
        return {"settle": lambda: True}

    install_admission_boundary(ledger, boundary)
    assert ledger.reserve(owner, {"calls": 1, "steps": 1, "work": 2})["ok"] is True
    assert seen and seen[0]["work"] == 2  # 边界先于扣账收到完整 charge
    with pytest.raises(RuntimeError, match="WORKFLOW_DURABLE_ADMISSION"):
        install_admission_boundary(ledger, boundary)  # 已使用


def test_admission_boundary_refusal_and_reinstall_denied() -> None:
    ledger = WorkflowResourceLedger(5, 5, LIMITS)

    def refuse(charge: dict, local: Any) -> Any:
        return None

    install_admission_boundary(ledger, refuse)
    with pytest.raises(RuntimeError, match="WORKFLOW_DURABLE_ADMISSION"):
        install_admission_boundary(ledger, refuse)  # 已安装
    assert ledger.reserve(object(), {"calls": 1, "steps": 1}) == {"ok": False, "code": "WORKFLOW_DURABLE_ADMISSION"}
    assert ledger.remaining()["calls"] == 5  # 边界拒绝不扣账


def test_ticket_split_child_moves_three_events_and_one_scope() -> None:
    release: list[int] = []
    parent_owner = object()
    ticket = ResourceTicket(parent_owner, 3, 0, 2, lambda count: release.append(count))
    child_owner = object()
    child = ticket.split_child(parent_owner, child_owner)
    assert child is not None
    assert ticket.event(parent_owner) is False  # 3-3=0
    for _ in range(3):
        assert child.event(child_owner) is True
    assert child.event(child_owner) is False
    assert child.terminal_read(child_owner) is False  # 子票据没有终止读取额度
    assert child.close(child_owner) is True
    assert release == [1]


def test_ticket_close_with_failing_settle_keeps_scope_held() -> None:
    owner = object()
    release: list[int] = []
    state = {"ok": True}

    def settle() -> bool:
        return state["ok"]

    ticket = ResourceTicket(owner, 2, 1, 1, lambda count: release.append(count), settle)
    assert ticket.close(owner) is True
    assert release == [1]
    refusing_owner = object()
    refusing = ResourceTicket(refusing_owner, 2, 1, 1, lambda count: release.append(count), lambda: False)
    assert refusing.close(refusing_owner) is False
    assert release == [1]  # 结算失败不得虚报活动占位已释放
    assert refusing.event(refusing_owner) is False  # 票据不再可用
    assert refusing.close(refusing_owner) is False  # 仍已关闭


def test_ticket_split_requires_no_settle_enough_events_and_scopes() -> None:
    owner = object()
    ticket = ResourceTicket(owner, 3, 0, 1, lambda count: None)  # activeScopes 1 < 2
    assert ticket.split_child(owner, object()) is None
    rich = ResourceTicket(owner, 3, 0, 2, lambda count: None, lambda: True)  # 带 settle 不可拆
    assert rich.split_child(owner, object()) is None


# ---------------------------------------------------------------------------
# WorkflowClock：注入 now 覆盖真实时间流逝敏感的行为（Python 特有测试接缝）。

class FakeNow:
    def __init__(self, start: float = 0.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t


def test_clock_zero_active_deadline_stops_at_construction() -> None:
    now = FakeNow()
    clock = WorkflowClock(30, UNDEFINED, 50, now=now)
    assert clock.check() is True
    now.t = 40.0
    assert clock.check() is False
    assert clock.reason == "active-timeout"
    assert clock.check() is False


def test_clock_wall_deadline_fires_even_when_active_paused() -> None:
    now = FakeNow()
    clock = WorkflowClock(1000, 100, 20, now=now)
    assert clock.activity(0, 1) is True  # published wait 暂停 active
    paused = clock.remaining()["activeMs"]
    now.t += 20.0
    assert clock.remaining()["activeMs"] == paused  # active 不累计
    assert clock.activity(1, 1) is True
    now.t += 10.0
    assert clock.remaining()["activeMs"] < paused  # 活动叶子恢复累计
    assert clock.activity(0, 1) is True
    now.t += 200.0  # wall 到期
    assert clock.check() is False
    assert clock.reason == "wall-timeout"


def test_clock_idle_without_published_wait_keeps_accruing_active() -> None:
    """WorkflowClock running 规则（resource-control.ts:338）：只有「真实已发布的用户等待」
    才暂停 active；空闲（无活动叶子）且无已发布等待时 active 时间继续累计。

    钉住 VAL-W02-1 的缺口：把 running 规则改成「空闲也暂停」时本用例必须失败。
    """
    now = FakeNow()
    clock = WorkflowClock(900, UNDEFINED, 100, now=now)
    assert clock.activity(0, 1) is True  # published wait → 暂停 active
    paused = clock.remaining()["activeMs"]
    now.t += 100.0
    assert clock.remaining()["activeMs"] == paused  # 暂停期间不累计
    assert clock.activity(0, 0) is True  # 空闲且无已发布等待 → running，active 继续累计
    now.t += 100.0
    assert clock.remaining()["activeMs"] == paused - 100
    now.t += 800.0  # 累计满 900 → active-timeout
    assert clock.check() is False
    assert clock.reason == "active-timeout"


def test_clock_settlement_window_is_not_reset_and_finish_is_once() -> None:
    now = FakeNow()
    clock = WorkflowClock(30, UNDEFINED, 50, now=now)
    assert clock.settlement_remaining() == 50  # 未开始
    now.t = 10.0
    first = clock.begin_settlement()
    assert first == 50
    now.t = 20.0
    assert clock.begin_settlement() == 40  # 同一终止窗口不重置
    assert clock.settlement_remaining() == 40
    now.t = 100.0
    assert clock.settlement_remaining() == 0
    clock.finish()
    before = clock.reason
    clock.stop("cancelled")
    assert clock.reason == before  # finish 之后 stop 不再改变状态
    assert clock.check() is False


def test_clock_external_cancel_and_zero_limits() -> None:
    from domain_harness.actor._protocol import AbortController

    controller = AbortController()
    clock = WorkflowClock(1000, UNDEFINED, 100, controller.signal, now=FakeNow())
    other = WorkflowClock(1000, UNDEFINED, 100, now=FakeNow())
    controller.abort()
    assert clock.reason == "cancelled"
    assert clock.check() is False
    assert other.check() is True
    other.finish()
    zero = WorkflowClock(0, UNDEFINED, 0, now=FakeNow())
    assert zero.reason == "active-timeout"
    zero.finish()
    with pytest.raises(ValueError, match="Invalid workflow clock limit"):
        WorkflowClock(-1, UNDEFINED, 100)


def test_clock_activity_bounds_and_running_rule() -> None:
    now = FakeNow()
    clock = WorkflowClock(1000, UNDEFINED, 100, now=FakeNow())
    assert clock.activity(0, 0) is True  # 无活动叶子也无等待 → running
    assert clock.activity(1, 0) is True
    with pytest.raises(ValueError, match="Invalid workflow activity"):
        clock.activity(4097, 0)
    with pytest.raises(ValueError, match="Invalid workflow activity"):
        clock.activity(0, -1)


def test_clock_signal_aborts_on_stop() -> None:
    now = FakeNow()
    clock = WorkflowClock(1000, UNDEFINED, 100, now=FakeNow())
    assert clock.signal.aborted is False
    clock.stop("cancelled")
    assert clock.signal.aborted is True
    assert clock.reason == "cancelled"


# ---------------------------------------------------------------------------
# safe_detail（节点投影的有限 JSON 元数据）

def test_safe_detail_accepts_finite_json_shapes() -> None:
    value = {"a": [1, True, None, "text"], "b": {"c": 1.5}}
    out = safe_detail(value, 10_000)
    assert out == value


def test_safe_detail_rejects_non_json_containers_and_cycles() -> None:
    class Slotted:  # noqa: B903 - 故意的非 JSON 容器样例
        __slots__ = ("x",)

    for bad in ({1, 2}, (1, 2), b"bytes", Slotted(), object()):
        with pytest.raises(RuntimeError, match="WORKFLOW_PROJECTION_INVALID"):
            safe_detail(bad, 10_000)
    cycle: dict = {}
    cycle["self"] = cycle
    with pytest.raises(RuntimeError, match="WORKFLOW_PROJECTION_INVALID"):
        safe_detail(cycle, 10_000)
    with pytest.raises(RuntimeError, match="WORKFLOW_PROJECTION_INVALID"):
        safe_detail({"k": float("nan")}, 10_000)
    with pytest.raises(RuntimeError, match="WORKFLOW_PROJECTION_INVALID"):
        safe_detail({1: "int-key"}, 10_000)


def test_safe_detail_limit_accounting() -> None:
    with pytest.raises(RuntimeError, match="WORKFLOW_PROJECTION_LIMIT"):
        safe_detail({"k": "x" * 200}, 100)
    with pytest.raises(RuntimeError, match="WORKFLOW_PROJECTION_LIMIT"):
        safe_detail({"k": [0] * 5000}, 10_000)
    big = safe_detail({"k": "y" * 90}, 100)
    assert big["k"] == "y" * 90
    with pytest.raises(RuntimeError, match="WORKFLOW_PROJECTION_LIMIT"):
        safe_detail("z" * 101, 100)


# ---------------------------------------------------------------------------
# RV-W02FIX-3：`WORKFLOW_MODEL_TOKEN_BUDGET` 的「无输出上限」分支必须有用例
# （resource-control.ts:238 `#outputLimit === undefined || outputTokens > #outputLimit`；
# `_resource.py` 的对应分支由 RV2-W02-3 起用 `is_undefined(self._output_limit)` 钉住）。
# 合法账本的 `model` 不带 `maxOutputTokens` → outputLimit 未定义 → 任何 modelCalls charge
# 一律拒绝且零扣账。此前的用例只钉超限侧（maxOutputTokens: 9 < outputTokens 10）。

def test_reserve_model_calls_without_output_limit_denied_and_not_charged() -> None:
    limits = {
        "maxWork": 400000, "maxEvents": 100, "maxActiveScopes": 4,
        "model": {"maxCalls": 4, "maxRetries": 2},
    }
    ledger = WorkflowResourceLedger(10, 10, limits)
    assert ledger._valid, "model 无 maxOutputTokens 不影响账本合法性"
    before = ledger.remaining()
    assert before["modelCalls"] == 4
    admission = ledger.reserve(object(), CHARGE)
    assert admission == {"ok": False, "code": "WORKFLOW_MODEL_TOKEN_BUDGET"}
    assert ledger.remaining() == before, "拒绝不得扣账"


def test_reserve_model_charge_allowed_when_output_limit_defined() -> None:
    """对照侧：model 带 maxOutputTokens 且 charge 不超限 → 正常出票（护栏，防止一刀切）。"""
    ledger = WorkflowResourceLedger(10, 10, LIMITS)
    admission = ledger.reserve(object(), CHARGE)
    assert admission["ok"] is True
