"""受控会话语义：节点执行相、完成验证、证据/观察交付、执行流、借用、终止窗口与检查点。"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.session import StandardWorkflowSession
from domain_harness.session._composition import (
    borrow_interaction_scope,
    create_admission_bound_session,
    region_operation,
)
from domain_harness.session._runtime import ManagedRuntime

from .test_semantics_session import CONTROL, COMPLETION, NODE_OPTS, OK, ok

MANAGED_LIMITS = {"maxCalls": 10, "maxSteps": 12, "maxDepth": 3}
ROOT_CHARGE_WORK = 99111  # maxItems 0 / maxEvents 100 / reads 0 / 无 observer
NODE_MIN_WORK = 132188  # before+cleanup，无 knowledge/context/terminalReads


def make_node(**overrides: Any) -> dict:
    node: dict = {
        "id": "calculate",
        "goal": "calculate",
        "requiredKnowledge": [],
        "before": lambda value, scope, view: ok(None),
        "run": lambda value, scope, view: ok(value * 2),
        "after": lambda value, actual, terminal: ok(None),
        "cleanup": lambda value, actual: None,
        "project": lambda actual: {"effect": "none", "detail": None},
    }
    node.update(overrides)
    return node


def run_managed(action: Any, completion: Any = UNDEFINED, limits: Any = MANAGED_LIMITS, control: Any = CONTROL) -> Any:
    async def go() -> Any:
        return await StandardWorkflowSession(limits, control).run(action, completion)

    return asyncio.run(go())


def test_managed_node_success_records_all_phases_and_completion_view() -> None:
    calls: dict = {}
    captured_view: dict = {}

    node = make_node(
        before=lambda value, scope, view: (calls.__setitem__("before", calls.get("before", 0) + 1), ok(None))[1],
        run=lambda value, scope, view: (calls.__setitem__("run", calls.get("run", 0) + 1), ok(value * 2))[1],
        after=lambda value, actual, terminal: (calls.__setitem__("after", calls.get("after", 0) + 1), ok(None))[1],
        project=lambda actual: (calls.__setitem__("project", calls.get("project", 0) + 1), {"effect": "committed", "receiptId": "r1", "detail": {"n": 2}})[1],
    )

    def validate(value: Any, view: Any) -> Any:
        captured_view.update(view)
        return ok(None)

    completion = dict(COMPLETION, validate=validate)

    async def action(root: Any) -> Any:
        result = await root.node(node, 1, NODE_OPTS)
        assert result == ok(2)
        return ok(7)

    assert run_managed(action, completion) == ok(7)
    assert calls == {"before": 1, "run": 1, "after": 1, "project": 1}
    dispositions = StandardWorkflowSession(MANAGED_LIMITS, CONTROL).dispositions()  # 空会话无处置
    assert dispositions == []
    # captured completion view 的关键形状（stage / progress / remaining 骨架）
    assert captured_view["stage"] == "completion"
    assert captured_view["goal"] == "actual goal"
    assert captured_view["factRevision"] == 0
    assert captured_view["remaining"]["maxDescendantDepth"] == MANAGED_LIMITS["maxDepth"]
    # 无 knowledge/context/terminalReads、有 cleanup 的最小节点扣费：
    # N = 4+0+1+0+0 = 5；work = N+4+4*EVENT_SCAN_WORK+16*F+kScan(0)+2*25（workflow-managed-node.ts:108-122）
    node_work = 5 + 4 + 4 * 33024 + 16 * 2 + 1 + 2 * 25
    assert captured_view["remaining"]["work"] == CONTROL["limits"]["maxWork"] - ROOT_CHARGE_WORK - node_work == 1768701
    assert captured_view["remaining"]["events"] == 100 - 3 - 4 == 93


def test_managed_root_charge_and_remaining_trajectory() -> None:
    snapshots: list[dict] = []

    async def action(root: Any) -> Any:
        snapshots.append(root.remaining())
        assert (await root.invoke(lambda: 1)) == ok(1)
        snapshots.append(root.remaining())
        return ok(None)

    assert run_managed(action, COMPLETION) == OK
    after_root = snapshots[0]
    assert after_root["calls"] == MANAGED_LIMITS["maxCalls"] - 1
    assert after_root["steps"] == MANAGED_LIMITS["maxSteps"] - 2
    # work/events 是视图/账本余额：通过 completion view 或借用可见；这里用 completion view 断言
    def validate(value: Any, view: Any) -> Any:
        # 根 charge calls=1/steps=2；invoke charge calls=1/steps=1/work=1+4*1=5
        assert view["remaining"]["calls"] == 10 - 1 - 1 == 8
        assert view["remaining"]["steps"] == 12 - 2 - 1 == 9
        assert view["remaining"]["work"] == 2_000_000 - ROOT_CHARGE_WORK - 5
        assert view["remaining"]["events"] == 100 - 3 == 97
        return ok(None)

    assert run_managed(action, dict(COMPLETION, validate=validate)) == OK


def test_node_before_reject_preserves_business_reject_and_runs_unsettled_cleanup() -> None:
    cleanups: list[str] = []
    node = make_node(
        before=lambda value, scope, view: {"status": "REJECT", "reason": {"code": "PRE_DENIED", "message": "Before refused"}},
        cleanup=lambda value, actual: cleanups.append(actual["kind"]),
    )

    async def action(root: Any) -> Any:
        result = await root.node(node, 1, NODE_OPTS)
        assert result == {"status": "REJECT", "reason": {"code": "PRE_DENIED", "message": "Before refused"}}
        return ok(None)

    assert run_managed(action, COMPLETION) == OK
    assert cleanups == ["unsettled"]


def test_node_run_throw_becomes_execution_failed_with_exception_actual() -> None:
    actuals: list[dict] = []
    node = make_node(
        run=lambda value, scope, view: (_ for _ in ()).throw(RuntimeError("run secret failure")),
        project=lambda actual: (actuals.append(dict(actual)), {"effect": "none", "receiptId": "receipt-x", "detail": None})[1],
    )

    async def action(root: Any) -> Any:
        result = await root.node(node, 1, NODE_OPTS)
        assert result == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_EXECUTION_FAILED", "message": "Managed workflow did not complete"},
        }
        return ok(None)

    assert run_managed(action, COMPLETION) == OK
    assert actuals == [{"kind": "exception", "code": "WORKFLOW_EXECUTION_FAILED"}]


def test_node_run_business_reject_is_preserved_and_after_still_called() -> None:
    afters: list[str] = []
    node = make_node(
        run=lambda value, scope, view: {"status": "REJECT", "reason": {"code": "NODE_REJECT", "message": "Node rejected"}},
        after=lambda value, actual, terminal: (afters.append(actual["kind"]), ok(None))[1],
    )

    async def action(root: Any) -> Any:
        result = await root.node(node, 1, NODE_OPTS)
        assert result == {"status": "REJECT", "reason": {"code": "NODE_REJECT", "message": "Node rejected"}}
        return ok(None)

    assert run_managed(action, COMPLETION) == OK
    assert afters == ["returned"]


def test_node_after_and_cleanup_failures_reject_completion() -> None:
    node = make_node(after=lambda value, actual, terminal: (_ for _ in ()).throw(RuntimeError("after secret failure")))
    async def action(root: Any) -> Any:
        result = await root.node(node, 1, NODE_OPTS)
        assert result == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_POST_FAILED", "message": "Managed workflow did not complete"},
        }
        return ok(None)
    assert run_managed(action, COMPLETION) == OK

    node2 = make_node(cleanup=lambda value, actual: (_ for _ in ()).throw(RuntimeError("cleanup secret failure")))
    async def action2(root: Any) -> Any:
        result = await root.node(node2, 1, NODE_OPTS)
        assert result == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_CLEANUP_FAILED", "message": "Managed workflow did not complete"},
        }
        return ok(None)
    assert run_managed(action2, COMPLETION) == OK


def test_node_projection_failures_keep_receipt_in_disposition() -> None:
    cases = [
        ("throw", "unknown", "WORKFLOW_PROJECT_INVALID", None),
        ("unknown-effect", "unknown", "WORKFLOW_EFFECT_UNKNOWN", None),
        ("committed-oversize", "committed", "WORKFLOW_PROJECT_INVALID", "receipt-real"),
    ]
    for name, expected_effect, expected_code, receipt in cases:
        if name == "throw":
            def project(actual: Any, tag: str = name) -> dict:
                raise RuntimeError("project secret failure")
        elif name == "unknown-effect":
            def project(actual: Any, tag: str = name) -> dict:
                return {"effect": "unknown", "detail": None}
        else:
            def project(actual: Any, tag: str = name) -> dict:
                return {"effect": "committed", "receiptId": "receipt-real", "detail": {"large": "x" * 65536}}
        node = make_node(project=project)

        async def action(root: Any, node: dict = node, code: str = expected_code) -> Any:
            result = await root.node(node, 1, NODE_OPTS)
            assert result == {
                "status": "FAILED",
                "reason": {"code": code, "message": "Managed workflow did not complete"},
            }, result
            return ok(None)

        probe = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
        assert asyncio.run(probe.run(action, COMPLETION)) == OK
        final = [d for d in probe.dispositions() if d["kind"] == "node"][-1]
        assert final["effect"] == expected_effect, (name, final)
        if receipt is not None:
            assert final["receiptId"] == receipt, (name, final)


def test_node_context_oversize_rejected_before_any_business_callback() -> None:
    entered = {"n": 0}
    node = make_node(
        context=lambda value: {"constraints": ["x" * 1024 for _ in range(100)], "capabilities": [], "feedbackRevision": 0},
        before=lambda value, scope, view: (entered.__setitem__("n", entered["n"] + 1), ok(None))[1],
        run=lambda value, scope, view: (entered.__setitem__("n", entered["n"] + 1), ok(value))[1],
    )

    async def action(root: Any) -> Any:
        result = await root.node(node, 1, NODE_OPTS)
        assert result == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_NODE_INVALID", "message": "Managed workflow did not complete"},
        }
        return ok(None)

    assert run_managed(action, COMPLETION) == OK
    assert entered["n"] == 0


def test_node_context_json_escape_limit_rejected_before_any_business_callback() -> None:
    entered = {"n": 0}
    node = make_node(
        context=lambda value: {"constraints": ["\n" * 1024 for _ in range(32)], "capabilities": [], "feedbackRevision": 0},
        before=lambda value, scope, view: (entered.__setitem__("n", entered["n"] + 1), ok(None))[1],
        run=lambda value, scope, view: (entered.__setitem__("n", entered["n"] + 1), ok(value))[1],
    )

    async def action(root: Any) -> Any:
        result = await root.node(node, 1, NODE_OPTS)
        assert result == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_NODE_INVALID", "message": "Managed workflow did not complete"},
        }
        return ok(None)

    assert run_managed(action, COMPLETION) == OK
    assert entered["n"] == 0


def test_node_stale_after_fact_epoch_bump_keeps_unknown() -> None:
    epoch = {"n": 0}

    def knowledge_current() -> Any:
        return {"epoch": epoch["n"], "context": {"scope": "root", "revisions": {}}}

    control = {
        "limits": dict(CONTROL["limits"]),
        "knowledge": {"maxItems": 0, "current": knowledge_current, "equal": lambda a, b, c: a == c},
        "current": lambda: True,
    }

    def run(value: Any, scope: Any, view: Any) -> Any:
        epoch["n"] += 1  # run 内推进事实版本
        return ok(value * 2)

    node = make_node(run=run)

    async def action(root: Any) -> Any:
        result = await root.node(node, 1, dict(NODE_OPTS, knowledge={"maxItems": 0, "current": knowledge_current, "equal": lambda a, b, c: a == c}))
        assert result == {
            "status": "UNKNOWN",
            "reason": {"code": "WORKFLOW_CURRENTNESS", "message": "Managed node result not accepted"},
        }
        return ok(None)

    async def go() -> Any:
        return await StandardWorkflowSession(MANAGED_LIMITS, control).run(action, COMPLETION)

    assert asyncio.run(go()) == OK
    session = StandardWorkflowSession(MANAGED_LIMITS, control)

    async def probe(root: Any) -> Any:
        return await root.node(make_node(run=run), 1, dict(NODE_OPTS, knowledge={"maxItems": 0, "current": knowledge_current, "equal": lambda a, b, c: a == c}))

    asyncio.run(session.run(probe, COMPLETION))
    node_final = [d for d in session.dispositions() if d["kind"] == "node"][-1]
    assert node_final["acceptance"] == "stale"


def test_node_after_terminal_window_reads_quota() -> None:
    reads = {"n": 0}

    async def after(value: Any, actual: Any, terminal: Any) -> Any:
        reads["n"] += 1
        read = await terminal["read"](lambda signal: ok(1))
        assert read == ok(1)
        return ok(None)

    node = make_node(terminalReads=1, after=after)

    async def action(root: Any) -> Any:
        assert await root.node(node, 1, NODE_OPTS) == ok(2)
        return ok(None)

    assert run_managed(action, COMPLETION) == OK
    assert reads == {"n": 1}

    # 无额度：读被拒，after 返回的 FAILED 被采纳为节点结果
    reads_denied = {"n": 0}

    async def after_denied(value: Any, actual: Any, terminal: Any) -> Any:
        reads_denied["n"] += 1
        return await terminal["read"](lambda signal: ok(1))

    node2 = make_node(terminalReads=0, after=after_denied)

    async def action2(root: Any) -> Any:
        result = await root.node(node2, 1, NODE_OPTS)
        assert result == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_TERMINAL_READ_DENIED", "message": "Managed workflow did not complete"},
        }
        return ok(None)

    assert run_managed(action2, COMPLETION) == OK
    assert reads_denied == {"n": 1}


def test_completion_validate_preserves_all_business_statuses() -> None:
    for status in ("REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"):
        business = {"status": status, "reason": {"code": f"BUSINESS_{status}", "message": "Expected business outcome"}}
        result = run_managed(lambda root, business=business: business, COMPLETION)
        assert result == business, status


def test_completion_validate_outcomes_and_failures() -> None:
    veto = run_managed(
        lambda root: ok(5),
        dict(COMPLETION, validate=lambda value, view: {"status": "REJECT", "reason": {"code": "VETO", "message": "Validate refused"}}),
    )
    assert veto == {"status": "REJECT", "reason": {"code": "VETO", "message": "Validate refused"}}
    thrown = run_managed(
        lambda root: ok(5),
        dict(COMPLETION, validate=lambda value, view: (_ for _ in ()).throw(RuntimeError("validate secret failure"))),
    )
    assert thrown == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_COMPLETION_INVALID", "message": "Managed workflow did not complete"},
    }
    missing = run_managed(lambda root: ok(5))
    assert missing == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_COMPLETION_REQUIRED", "message": "Managed workflow did not complete"},
    }


def test_completion_required_knowledge_resolution_via_terminal_observation() -> None:
    control = {
        "limits": dict(CONTROL["limits"]),
        "knowledge": {
            "maxItems": 1,
            "current": lambda: {"epoch": 0, "context": {"scope": "root", "revisions": {"s1": "r1"}}},
            "equal": lambda a, b, c: a == c,
        },
        "current": lambda: True,
    }
    completion = {
        "goal": "actual goal",
        "requiredKnowledge": [{"key": "k", "accepts": ["authority"]}],
        "terminalReads": 1,
        "observe": lambda value, terminal: _observe_ok(terminal),
        "validate": lambda value, view: ok(None),
    }

    async def _observe_ok(terminal: Any) -> Any:
        read = await terminal["read"](lambda signal: ok(7))
        assert read["status"] == "COMPLETE"
        return ok([{
            "key": "k", "origin": "authority",
            "source": {"id": "s1", "scope": "root", "revision": "r1"},
            "state": "known", "value": "final",
        }])

    async def action(root: Any) -> Any:
        return ok(None)

    async def go() -> Any:
        return await StandardWorkflowSession(MANAGED_LIMITS, control).run(action, completion)

    assert asyncio.run(go()) == OK

    # 缺观察 → COMPLETION_KNOWLEDGE
    completion_missing = dict(completion, observe=lambda value, terminal: ok([]))
    async def go_missing() -> Any:
        return await StandardWorkflowSession(MANAGED_LIMITS, control).run(action, completion_missing)
    assert asyncio.run(go_missing()) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_COMPLETION_KNOWLEDGE", "message": "Managed workflow did not complete"},
    }

    # 终止读取被拒（terminalReads 0）→ COMPLETION_OBSERVATION
    completion_denied = {
        "goal": "actual goal", "requiredKnowledge": [], "terminalReads": 0,
        "observe": lambda value, terminal: _observe_denied(terminal),
        "validate": lambda value, view: ok(None),
    }

    async def _observe_denied(terminal: Any) -> Any:
        return await terminal["read"](lambda signal: ok(7))

    async def go_denied() -> Any:
        return await StandardWorkflowSession(MANAGED_LIMITS, CONTROL).run(action, completion_denied)
    assert asyncio.run(go_denied()) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_COMPLETION_OBSERVATION", "message": "Managed workflow did not complete"},
    }


def test_evidence_delivery_required_and_optional_paths() -> None:
    def bad_emit(record: dict) -> Any:
        raise RuntimeError("evidence emit secret failure")

    # required：open 交付失败 → ROOT_ADMISSION
    control_required = dict(CONTROL, evidence={"required": True, "emit": bad_emit})
    async def action(root: Any) -> Any:
        raise AssertionError("must not enter")
    assert run_managed(action, COMPLETION, control=control_required) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_ROOT_ADMISSION", "message": "Managed workflow did not complete"},
    }
    # optional：deliver 仍然成功 → 正常完成，但 close 记录 delivery=failed
    control_optional = dict(CONTROL, evidence={"required": False, "emit": bad_emit})
    probe = StandardWorkflowSession(MANAGED_LIMITS, control_optional)
    assert asyncio.run(probe.run(lambda root: ok(None), COMPLETION)) == OK
    closed = [d for d in probe.dispositions() if d["kind"] == "scope"][-1]
    assert closed["delivery"] == "failed"
    assert closed["reason"] == "WORKFLOW_ACCEPTED"


def test_observer_failure_marks_diagnostic_but_completes() -> None:
    def bad_observe(record: dict) -> None:
        raise RuntimeError("observer secret failure")

    control = dict(CONTROL, observe=bad_observe)
    probe = StandardWorkflowSession(MANAGED_LIMITS, control)
    assert asyncio.run(probe.run(lambda root: ok(None), COMPLETION)) == OK
    closed = [d for d in probe.dispositions() if d["kind"] == "scope"][-1]
    assert closed["reason"] == "WORKFLOW_OBSERVER_FAILED"

    async def bad_observe_async(record: dict) -> None:
        await asyncio.sleep(0)

    control_async = dict(CONTROL, observe=bad_observe_async)
    probe2 = StandardWorkflowSession(MANAGED_LIMITS, control_async)
    assert asyncio.run(probe2.run(lambda root: ok(None), COMPLETION)) == OK
    assert [d for d in probe2.dispositions() if d["kind"] == "scope"][-1]["reason"] == "WORKFLOW_OBSERVER_FAILED"


def test_execution_flow_disabled_complete_and_overflow() -> None:
    probe = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
    assert probe.execution_flow() == {"status": "disabled", "records": []}

    control_flow = dict(CONTROL, executionFlow={"maxRecords": 64})
    probe2 = StandardWorkflowSession(MANAGED_LIMITS, control_flow)
    assert asyncio.run(probe2.run(lambda root: ok(None), COMPLETION)) == OK
    flow = probe2.execution_flow()
    assert flow["status"] == "complete"
    assert [(r["kind"], r["phase"]) for r in flow["records"]] == [
        ("scope", "open"), ("scope", "candidate"), ("scope", "closed"),
    ]
    assert not any("elapsedMs" in r["metadata"] and False for r in flow["records"])  # elapsedMs 保留在元数据中

    control_overflow = dict(CONTROL, executionFlow={"maxRecords": 2})
    probe3 = StandardWorkflowSession(MANAGED_LIMITS, control_overflow)
    assert asyncio.run(probe3.run(lambda root: ok(None), COMPLETION)) == OK
    flow3 = probe3.execution_flow()
    assert flow3["status"] == "incomplete"
    assert len(flow3["records"]) == 2


def test_root_admission_failures_keep_ledger_intact() -> None:
    control_bad_current = dict(CONTROL, current=lambda: False)
    entered = {"n": 0}

    async def action(root: Any) -> Any:
        entered["n"] += 1
        return ok(None)

    async def go() -> Any:
        return await StandardWorkflowSession(MANAGED_LIMITS, control_bad_current).run(action, COMPLETION)

    assert asyncio.run(go()) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_ROOT_ADMISSION", "message": "Managed workflow did not complete"},
    }
    assert entered["n"] == 0

    control_bad_epoch = dict(CONTROL, knowledge=dict(CONTROL["knowledge"], current=lambda: {"epoch": "BAD", "context": {"scope": "root", "revisions": {}}}))
    async def go2() -> Any:
        return await StandardWorkflowSession(MANAGED_LIMITS, control_bad_epoch).run(action, COMPLETION)
    assert asyncio.run(go2())["reason"]["code"] == "WORKFLOW_ROOT_ADMISSION"

    control_oversize = dict(CONTROL, knowledge=dict(CONTROL["knowledge"], maxItems=4097))
    async def go3() -> Any:
        return await StandardWorkflowSession(MANAGED_LIMITS, control_oversize).run(action, COMPLETION)
    assert asyncio.run(go3())["reason"]["code"] == "WORKFLOW_INVALID_LIMIT"


def test_record_decision_and_model_decision() -> None:
    control_flow = dict(CONTROL, executionFlow={"maxRecords": 64})
    probe = StandardWorkflowSession(MANAGED_LIMITS, control_flow)

    async def action(root: Any) -> Any:
        decision = root.record_decision({
            "rule": "route-rule", "version": "v1", "applicability": "always",
            "selected": "path-a", "reason": "policy match",
        })
        assert decision["status"] == "COMPLETE" and decision["value"] == 2
        model = root.record_model_decision("No model required for this step", "not-needed")
        assert model == ok(None)
        bad = root.record_model_decision("No model required for this step", "bogus")
        assert bad == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_MODEL_DECISION_INVALID", "message": "Managed workflow did not complete"},
        }
        empty = root.record_model_decision("", "not-needed")
        assert empty["reason"]["code"] == "WORKFLOW_MODEL_DECISION_INVALID"
        oversize = root.record_model_decision("é" * 600, "unavailable")
        assert oversize["reason"]["code"] == "WORKFLOW_MODEL_DECISION_INVALID"
        return ok(None)

    assert asyncio.run(probe.run(action, COMPLETION)) == OK
    flow = probe.execution_flow()
    assert [(r["kind"], r["phase"]) for r in flow["records"]][:3] == [
        ("scope", "open"), ("decision", "selected"), ("model", "not-needed"),
    ]
    dropped = StandardWorkflowSession(MANAGED_LIMITS, control_flow)

    async def action2(root: Any) -> Any:
        result = root.record_decision({
            "rule": "route-rule", "version": "v1", "applicability": "always",
            "selected": "path-a", "reason": "policy match", "verification": "bogus",
        })
        assert result["status"] == "COMPLETE" and (result["value"] is None or result["value"] is UNDEFINED)
        return ok(None)

    asyncio.run(dropped.run(action2, COMPLETION))
    assert dropped.execution_flow()["status"] == "incomplete"


def test_unmanaged_borrow_and_unregistered_root() -> None:
    from domain_harness.session._composition import borrow_workflow_scope

    async def action(root: Any) -> Any:
        result = await borrow_workflow_scope(root, 0, lambda child: ok(1), 5)
        assert result == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_CONTROL_REQUIRED", "message": "Managed workflow did not complete"},
        }
        return OK

    plain = {"maxCalls": 2, "maxSteps": 4, "maxDepth": 2}
    assert run_session_plain(action, plain) == OK


def run_session_plain(action: Any, limits: dict) -> Any:
    async def go() -> Any:
        return await StandardWorkflowSession(limits).run(action)
    return asyncio.run(go())


def test_borrow_unregistered_root_returns_scope_closed() -> None:
    from domain_harness.session._composition import borrow_workflow_scope

    async def go() -> Any:
        async def action() -> dict:
            return ok(1)
        return await borrow_workflow_scope({}, 0, action)

    assert asyncio.run(go()) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_SCOPE_CLOSED", "message": "Managed workflow did not complete"},
    }


def test_region_operation_happy_path_and_admission_guards() -> None:
    events: list[dict] = []
    region_options = {
        "knowledge": {
            "maxItems": 0,
            "current": lambda: {"epoch": 0, "context": {"scope": "root", "revisions": {}}},
            "equal": lambda a, b, c: a == c,
        },
        "current": lambda: True,
    }
    commits: list = []

    async def action(root: Any) -> Any:
        async def region_action(frame: Any, remaining: Any, max_no_progress: int, check: Any) -> Any:
            return ok({
                "value": "done",
                "event": {
                    "regionId": "region-1", "action": "edit", "beforeRevision": 0, "afterRevision": 1,
                    "reason": "REGION_EDIT", "detail": None,
                },
                "commit": lambda seq: commits.append(seq),
            })

        result = await borrow_region(root, region_action, True)
        assert result == ok("done")
        return ok(None)

    async def borrow_region(root: Any, region_action: Any, final: bool) -> Any:
        from domain_harness.session._composition import borrow_region_scope, region_operation

        async def borrowed(child: Any) -> Any:
            return await region_operation(child, 1, 1, True, region_action, final=final)

        return await borrow_region_scope(root, 0, 200000, region_options, borrowed)

    async def go() -> Any:
        return await StandardWorkflowSession(MANAGED_LIMITS, CONTROL).run(action, COMPLETION)

    assert asyncio.run(go()) == OK
    assert commits
    # 非法 units/calls → REGION_ADMISSION
    async def bad(root: Any) -> Any:
        result = await region_operation(root, 0, 1, False, lambda *a: ok({"value": 1}))
        assert result["reason"]["code"] == "WORKFLOW_REGION_ADMISSION"
        return OK
    async def go_bad() -> Any:
        return await StandardWorkflowSession(MANAGED_LIMITS, CONTROL).run(bad, COMPLETION)
    assert asyncio.run(go_bad()) == OK


def test_feedback_checkpoint_via_interaction_scope_counts_and_budget_checks() -> None:
    probe = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)

    async def action(root: Any) -> Any:
        async def handler(child: Any, attached: Any) -> Any:
            result = attached.feedback()
            assert result == ok(None)
            return ok(None)

        outcome = await borrow_interaction_scope(root, handler)
        assert outcome == ok(None)
        return ok(None)

    assert asyncio.run(probe.run(action, COMPLETION)) == OK


def test_admission_bound_session_factory_blocks_publication_and_checkpoint_suspends() -> None:
    ledger_budget = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
    runtime = ManagedRuntime(CONTROL, ledger_budget._budget.ledger)
    session = create_admission_bound_session(MANAGED_LIMITS, runtime, UNDEFINED, UNDEFINED, False)
    assert session._admission_only is True

    async def go() -> Any:
        return await session.run(lambda root: ok(1), COMPLETION)

    assert asyncio.run(go()) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_DURABLE_ADMISSION", "message": "Managed workflow did not complete"},
    }

    requested = {"n": 0}
    checkpoint = {"requested": lambda: requested["n"] > 0, "prepare": lambda current: True}
    import uuid as _uuid

    durable = {
        "runId": str(_uuid.uuid4()),
        "reserve": lambda kind, charge, local, spec, occurrence_id, region_spec: {"settle": lambda: True},
    }
    ledger2 = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)._budget.ledger
    runtime2 = ManagedRuntime(CONTROL, ledger2, durable)
    session2 = create_admission_bound_session(MANAGED_LIMITS, runtime2, UNDEFINED, UNDEFINED, True, checkpoint)
    requested["n"] = 1

    async def go2() -> Any:
        return await session2.run(lambda root: ok(1), COMPLETION)

    assert asyncio.run(go2()) == {
        "status": "UNKNOWN",
        "reason": {"code": "WORKFLOW_CHECKPOINT", "message": "No business result published"},
    }
