"""HYG2（CTRL-OBS-10）字段级「键缺失 ≠ null」语义测试——参照工具驱动不到的公共入口直测。

每个断言的期望都从 TS 源码行推导（两端 ``file:line`` 随断言给出），形态先经 Node
v22.23.3（TS dist @7775242a）逐一实测；「值为 null」与「键缺失」成对出现。参照工具能
驱动的会话入口形态在 ``reference/ts-record-*.jsonl``（session-runtime/hyg2-* 八例），
此处只覆盖直构内部对象（账本、快照、校验函数、deliver 死路等）。
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.base._sentinel import is_undefined
from domain_harness.session._composition import RootBudget
from domain_harness.session._resource import WorkflowResourceLedger
from domain_harness.session._runtime import ManagedRuntime, snapshot_control, valid_managed_control

V8_IN_MESSAGE = "Cannot use 'in' operator to search for 'maxReservedTokens' in {}"


def _kcurrent() -> dict:
    return {"epoch": 1, "context": {"scope": "s", "revisions": {}}}


def _control(**overrides: Any) -> dict:
    control: dict = {
        "limits": {
            "maxWork": 2000000, "maxEvents": 100, "maxActiveScopes": 10, "maxNoProgress": 5,
            "maxActiveMs": 10000, "maxSettlementMs": 1000,
        },
        "knowledge": {"maxItems": 0, "current": _kcurrent, "equal": lambda key, left, right: left == right},
        "current": lambda: True,
    }
    control.update(overrides)
    return control


def _reserve_with(limits: Any, charge: dict) -> Any:
    ledger = WorkflowResourceLedger(8, 8, limits)
    admission = ledger.reserve({}, charge)
    return "ok" if admission["ok"] else admission["code"]


# ---------------------------------------------------------------------------
# resource-control.ts:165 `!(model && 'maxReservedTokens' in model && model.maxReservedTokens !== undefined)`

@pytest.mark.parametrize("primitive", ["x", 5, True, 0.5])
def test_ledger_model_truthy_primitive_in_operator_raises_v8_typeerror(primitive: Any) -> None:
    # TS（Node 实测 A5-A7）：truthy 原始值的 `'maxReservedTokens' in model` 抛
    # TypeError: Cannot use 'in' operator to search for 'maxReservedTokens' in x/5/true/0.5。
    with pytest.raises(TypeError) as excinfo:
        WorkflowResourceLedger(4, 4, {"model": primitive})
    assert str(excinfo.value) == V8_IN_MESSAGE.format(
        "x" if primitive == "x" else ("true" if primitive is True else str(primitive))
    )


@pytest.mark.parametrize("falsy", ["", 0, 0.0, False, None])
def test_ledger_model_falsy_short_circuits_valid(falsy: Any) -> None:
    # TS `model && …`：falsy（含 null）短路放行（Node 实测 A3/A4；缺失同型）。
    ledger = WorkflowResourceLedger(4, 4, {"model": falsy})
    assert ledger.remaining()["modelCalls"] == 0


def test_ledger_model_array_index_semantics_and_missing_key() -> None:
    # TS：数组的 `in` 查下标，字符串键查不到 → 合法（Node 实测 A8）；键缺失同型放行。
    assert WorkflowResourceLedger(4, 4, {"model": ["a", "b"]}).remaining()["modelCalls"] == 0
    assert WorkflowResourceLedger(4, 4, {}).remaining()["modelCalls"] == 0


# ---------------------------------------------------------------------------
# resource-control.ts:216 `'reservedTokens' in charge && charge.reservedTokens !== undefined`

def test_charge_reserved_tokens_null_is_provided_and_denied() -> None:
    # TS（Node 实测 A11）：null !== undefined → WORKFLOW_INVALID_LIMIT。
    assert _reserve_with({"maxWork": 10}, {"calls": 1, "steps": 1, "reservedTokens": None}) == "WORKFLOW_INVALID_LIMIT"


def test_charge_reserved_tokens_missing_is_exempt() -> None:
    # 键缺失对照组（Node 实测 A12）。
    assert _reserve_with({"maxWork": 10}, {"calls": 1, "steps": 1}) == "ok"


# ---------------------------------------------------------------------------
# runtime.ts:100-107 snapshotControl（session 入口经 composition.ts:825 到达）

def test_snapshot_control_null_control_raises_in_ts_read_order() -> None:
    # TS（Node 实测 B10）：`const limits = control.limits` 先于展开 → TypeError reading 'limits'。
    with pytest.raises(TypeError) as excinfo:
        snapshot_control(None)
    assert str(excinfo.value) == "Cannot read properties of null (reading 'limits')"


@pytest.mark.parametrize("primitive", ["x", 5, True])
def test_snapshot_control_primitive_control_hits_undefined_model_read(primitive: Any) -> None:
    # TS（Node 实测 B11/B12）：('x').limits → undefined → undefined.model → TypeError reading 'model'。
    with pytest.raises(TypeError) as excinfo:
        snapshot_control(primitive)
    assert str(excinfo.value) == "Cannot read properties of undefined (reading 'model')"


def test_snapshot_control_null_limits_raises_model_read() -> None:
    # TS（Node 实测 B1）：{...null} 展开不抛，抛点在 limits.model。
    with pytest.raises(TypeError) as excinfo:
        snapshot_control({"limits": None, "knowledge": {"maxItems": 4}, "current": lambda: True})
    assert str(excinfo.value) == "Cannot read properties of null (reading 'model')"


def test_snapshot_control_model_shapes_follow_js_spread() -> None:
    # TS（Node 实测 B2-B6）：null → {}（键仍在）；'x' → {"0":"x"}；数字/布尔 → {}；数组 → 下标键；
    # 缺失 → 不带 model 键（runtime.ts:103 `limits.model === undefined ? {} : …`）。
    base = {"knowledge": {"maxItems": 4, "current": _kcurrent}, "current": lambda: True}
    assert snapshot_control({**base, "limits": {"maxNoProgress": 1, "model": None}})["limits"] == {"maxNoProgress": 1, "model": {}}
    assert snapshot_control({**base, "limits": {"model": "x"}})["limits"] == {"model": {"0": "x"}}
    assert snapshot_control({**base, "limits": {"model": 5}})["limits"] == {"model": {}}
    assert snapshot_control({**base, "limits": {"model": True}})["limits"] == {"model": {}}
    assert snapshot_control({**base, "limits": {"model": ["a", "b"]}})["limits"] == {"model": {"0": "a", "1": "b"}}
    assert "model" not in snapshot_control({**base, "limits": {"maxNoProgress": 1}})["limits"]


def test_snapshot_control_nullish_optional_sections_keep_empty_object_key() -> None:
    # TS（Node 实测 B7-B9）：knowledge null → knowledge:{}；executionFlow/evidence null →
    # {} 键仍在（旧实现省键/掩蔽）。
    snapshot = snapshot_control({"limits": {}, "knowledge": None, "current": lambda: True})
    assert snapshot["knowledge"] == {}
    snapshot = snapshot_control({**_control(), "executionFlow": None, "evidence": None})
    assert snapshot["executionFlow"] == {}
    assert snapshot["evidence"] == {}


def test_snapshot_control_missing_sections_unchanged() -> None:
    # 键缺失对照组：knowledge 缺失 → {}（{...undefined}）；executionFlow/evidence 缺失 → 不带键。
    snapshot = snapshot_control({"limits": {"maxNoProgress": 1}, "current": lambda: True})
    assert snapshot["knowledge"] == {}
    assert "executionFlow" not in snapshot and "evidence" not in snapshot


# ---------------------------------------------------------------------------
# runtime.ts:110-119 validManagedControl（直构 ManagedRuntime 路径；session 入口经 :284）

def test_vmc_null_property_reads_raise_v8_typeerrors() -> None:
    # TS（Node 实测 C3-C7）：nullish 宿主对象在对应 && 位置抛 V8 同文案 TypeError。
    with pytest.raises(TypeError) as e1:
        valid_managed_control({**_control(), "executionFlow": None})
    assert str(e1.value) == "Cannot read properties of null (reading 'maxRecords')"
    with pytest.raises(TypeError) as e2:
        valid_managed_control({**_control(), "evidence": None})
    assert str(e2.value) == "Cannot read properties of null (reading 'emit')"
    with pytest.raises(TypeError) as e3:
        valid_managed_control({**_control(), "limits": None})
    assert str(e3.value) == "Cannot read properties of null (reading 'maxNoProgress')"
    with pytest.raises(TypeError) as e4:
        valid_managed_control({**_control(), "knowledge": None})
    assert str(e4.value) == "Cannot read properties of null (reading 'maxItems')"
    with pytest.raises(TypeError) as e5:
        valid_managed_control(None)
    assert str(e5.value) == "Cannot read properties of null (reading 'limits')"


def test_vmc_missing_limits_key_reads_undefined_maxNoProgress() -> None:
    # TS（Node 实测 D7）：control 无 limits 键 → undefined.maxNoProgress → TypeError。
    control = _control()
    del control["limits"]
    with pytest.raises(TypeError) as excinfo:
        valid_managed_control(control)
    assert str(excinfo.value) == "Cannot read properties of undefined (reading 'maxNoProgress')"


def test_vmc_non_object_sections_are_invalid_not_crash() -> None:
    # TS（Node 实测 C13/C14）：'x'.maxRecords / 'x'.maxNoProgress → undefined → valid 假 → false。
    assert valid_managed_control({**_control(), "executionFlow": "x"}) is False
    assert valid_managed_control({**_control(), "limits": "x"}) is False


def test_vmc_executionflow_default_max_when_limits_max_events_missing() -> None:
    # TS（Node 实测 C9b/C9c）：valid(n, l.maxEvents) 的第二参 undefined → 缺省参数 2**31-1；
    # maxRecords null → valid(null) 假（C10）。
    control = _control()
    control["limits"] = {"maxNoProgress": 5}
    assert valid_managed_control({**control, "executionFlow": {"maxRecords": 100}}) is True
    assert valid_managed_control({**control, "executionFlow": {"maxRecords": 0}}) is False
    assert valid_managed_control({**_control(), "executionFlow": {"maxRecords": None}}) is False


def test_vmc_rank_and_observe_null_rejected_missing_exempt() -> None:
    # runtime.ts:115/:117 `=== undefined` 只豁免缺失（RV2-W02-3 锁定）。
    assert valid_managed_control({**_control(), "observe": None}) is False
    assert valid_managed_control({**_control(), "observe": lambda record: None}) is True
    knowledge_rank_null = _control()
    knowledge_rank_null["knowledge"] = {**knowledge_rank_null["knowledge"], "rank": None}
    assert valid_managed_control(knowledge_rank_null) is False


# ---------------------------------------------------------------------------
# ManagedRuntime 直构（runtime.ts:283-285）；executionFlow()（:304）；deliver（:711/:716-722）

def _runtime_with(control: dict) -> ManagedRuntime:
    # 账本限额与 control 解耦（UNDEFINED 非托管）：本组用例构造期即拒绝，不发生 reserve；
    # 不能先下标 control["limits"]——缺键/null 形态正是被测行为。
    return ManagedRuntime(control, WorkflowResourceLedger(10**6, 10**6, UNDEFINED))


def test_runtime_construction_rejects_null_observe_and_sections() -> None:
    # TS（Node 实测 D2-D4）：executionFlow/evidence null → V8 TypeError；observe null → RangeError。
    with pytest.raises(TypeError) as e1:
        _runtime_with({**_control(), "executionFlow": None})
    assert str(e1.value) == "Cannot read properties of null (reading 'maxRecords')"
    with pytest.raises(TypeError) as e2:
        _runtime_with({**_control(), "evidence": None})
    assert str(e2.value) == "Cannot read properties of null (reading 'emit')"
    with pytest.raises(ValueError) as e3:
        _runtime_with({**_control(), "observe": None})
    assert str(e3.value) == "Invalid managed workflow options"


def test_execution_flow_null_is_incomplete_missing_is_disabled() -> None:
    # runtime.ts:304 `this.control.executionFlow === undefined ? 'disabled' : …`（Node 实测 I1 的
    # :304 分支经构造后改写观测；null 形态在 TS 由校验拒绝，此处对齐源码口径）。
    runtime = _runtime_with(_control())
    assert runtime.execution_flow()["status"] == "disabled"
    runtime.control["executionFlow"] = None
    assert runtime.execution_flow()["status"] == "incomplete"
    del runtime.control["executionFlow"]
    assert runtime.execution_flow()["status"] == "disabled"


def _scope_record(scope_id: str) -> dict:
    return {
        "kind": "scope", "phase": "open", "runId": "run", "scopeId": scope_id, "seq": 1,
        "factRevision": 1, "stage": "root", "reason": "x", "localQuiescent": False,
        "delivery": "not-required",
    }


def test_deliver_null_observe_sets_diagnostic_and_still_delivers() -> None:
    # runtime.ts:711 `observe !== undefined`：null 进入分支 → 调用抛错被吞 → diagnostic=True
    # （TS 死路：校验已拒 null observe；Node 实测 J1b 经构造后改写 control 观测同型）。
    control = _control()
    runtime = _runtime_with(control)
    scope = SimpleNamespace(diagnostic=False, delivery="not-required")
    control["observe"] = None
    assert runtime.deliver(scope, _scope_record("s1")) is True
    assert scope.diagnostic is True


def test_deliver_null_evidence_marks_failed_then_required_read_raises() -> None:
    # runtime.ts:716-722：evidence null → try 内 `evidence.emit` 读取抛 TypeError('emit') 被
    # catch → delivery='failed' → catch 内 `evidence.required` 读取抛 TypeError('required')
    # 并向 deliver 调用方传播（Node 实测 J2b；TS 死路，经构造后改写 control 观测同型）。
    control = _control()
    runtime = _runtime_with(control)
    scope = SimpleNamespace(diagnostic=False, delivery="not-required")
    control["evidence"] = None
    with pytest.raises(TypeError) as excinfo:
        runtime.deliver(scope, _scope_record("s2"))
    assert str(excinfo.value) == "Cannot read properties of null (reading 'required')"
    assert scope.delivery == "failed"


def test_deliver_absent_observe_and_evidence_untouched() -> None:
    # 键缺失对照组：无 observe/evidence → 交付照常，无诊断、delivery 原样。
    runtime = _runtime_with(_control())
    scope = SimpleNamespace(diagnostic=False, delivery="not-required")
    assert runtime.deliver(scope, _scope_record("s3")) is True
    assert scope.diagnostic is False and scope.delivery == "not-required"


# ---------------------------------------------------------------------------
# composition.ts:61 RootBudget `control?.limits`（直构；session 入口恒经快照，见 reference/*）

def test_root_budget_null_limits_is_managed_zero_budget() -> None:
    # TS（Node 实测 H1 经源码对齐；round-3 补 reserve 断言）：control={limits:null} →
    # `control?.limits`（composition.ts:61-63）→ null → 账本 managed、各维度归零
    # （resource-control.ts:151-157 `limits !== undefined` + `?? 0`）→
    # reserve({calls:1,steps:1,work:1}) 命中 work 1 > #work 0 →
    # **WORKFLOW_WORK_BUDGET**（Node 探针 rootbudget.mjs：managed-null → WORKFLOW_WORK_BUDGET）。
    # unmanaged 形态会给出 WORKFLOW_INVALID_LIMIT（:216-217），两者由此区分。
    budget = RootBudget({"maxCalls": 8, "maxSteps": 8, "maxDepth": 2}, {"limits": None})
    remaining = budget.ledger.remaining()
    assert remaining == {"calls": 8, "steps": 8, "work": 0, "events": 0, "activeScopes": 0, "modelCalls": 0, "modelRetries": 0}
    admission = budget.ledger.reserve(budget, {"calls": 1, "steps": 1, "work": 1})
    assert admission == {"ok": False, "code": "WORKFLOW_WORK_BUDGET"}


def test_root_budget_empty_control_limits_key_missing_is_unmanaged() -> None:
    # 对照组（Node 探针 rootbudget.mjs）：control={} → `control.limits` 读出 undefined（键缺失）
    # → 账本非托管 → 同 charge 命中 resource-control.ts:216-217
    # `!this.#managed && managed.some(n => n !== 0)` → **WORKFLOW_INVALID_LIMIT**。
    budget = RootBudget({"maxCalls": 8, "maxSteps": 8, "maxDepth": 2}, {})
    admission = budget.ledger.reserve(budget, {"calls": 1, "steps": 1, "work": 1})
    assert admission == {"ok": False, "code": "WORKFLOW_INVALID_LIMIT"}


def test_root_budget_absent_control_is_unmanaged() -> None:
    # 键缺失对照组：`control?.limits` → undefined → 非托管账本（TS 可选链短路）；
    # round-3 补 reserve 断言：unmanaged 形态下 managed 维度必须全零才可能放行。
    budget = RootBudget({"maxCalls": 8, "maxSteps": 8, "maxDepth": 2}, UNDEFINED)
    assert budget.ledger._managed is False
    # 非托管形态只允许 managed 维度全零的 charge（calls/steps 纯旧口径）→ 正常放行。
    admission = budget.ledger.reserve(budget, {"calls": 1, "steps": 1})
    assert admission["ok"] is True and admission["ticket"] is not None


def test_ledger_model_array_element_is_not_a_property_admits() -> None:
    """RV-HYG2-3：JS ``in`` 对数组是属性查找——元素 ``"maxReservedTokens"`` 不是下标，
    Python list 亦无自定义属性 → 查不到 → ``#valid`` 为真（Node 实测 M1/M2：含该元素的
    数组 admitted；对照 M5：带自定义属性 ``maxReservedTokens`` 的数组命中 → invalid）。"""
    for model in (["maxReservedTokens"], ["a", "maxReservedTokens"]):
        ledger = WorkflowResourceLedger(8, 8, {"maxWork": 100, "maxEvents": 10, "maxActiveScopes": 2, "model": model})
        assert ledger._valid is True


def test_ledger_model_dict_with_reserved_key_denies() -> None:
    # 对照组（Node 实测 M3）：对象含键 ``maxReservedTokens``（非 undefined）→ ``in`` 命中
    # → ``#valid`` 为假（resource-control.ts:165）。
    ledger = WorkflowResourceLedger(8, 8, {"maxWork": 100, "maxEvents": 10, "maxActiveScopes": 2, "model": {"maxReservedTokens": 1}})
    assert ledger._valid is False


def test_ledger_null_limits_is_managed_zero_budget() -> None:
    # resource-control.ts:151 `limits !== undefined`：null 仍 managed；`limits?.x ?? 0` 归零
    # （Node 实测 A2；缺失 → 非托管，键缺失对照组见 existing W02 tests）。
    ledger = WorkflowResourceLedger(4, 4, None)
    assert ledger.remaining() == {"calls": 4, "steps": 4, "work": 0, "events": 0, "activeScopes": 0, "modelCalls": 0, "modelRetries": 0}


def test_session_run_null_execution_flow_and_evidence_fail_invalid_limit() -> None:
    # composition.ts:832/:877（Node 实测 G3/R1/R2）：session 入口的 null 形态已在
    # reference/session-runtime/hyg2-* 参照锁定；此处补直跑断言防回归。
    from domain_harness.session import StandardWorkflowSession

    async def run(control: Any) -> Any:
        session = StandardWorkflowSession({"maxCalls": 10**6, "maxSteps": 10**6, "maxDepth": 2}, control)
        return await session.run(lambda root: {"status": "COMPLETE", "value": 1}, {
            "goal": "g", "requiredKnowledge": [], "terminalReads": 0, "validate": lambda value, view: {"status": "COMPLETE", "value": None},
        })

    control = _control()
    control["executionFlow"] = None
    result = asyncio.run(run(control))
    assert result == {"status": "FAILED", "reason": {"code": "WORKFLOW_INVALID_LIMIT", "message": "Managed workflow did not complete"}}
    control2 = _control()
    control2["evidence"] = None
    result2 = asyncio.run(run(control2))
    assert result2["reason"]["code"] == "WORKFLOW_INVALID_LIMIT"


def test_session_constructor_null_control_raises_v8_typeerror() -> None:
    # composition.ts:825（Node 实测 G1）：control null → snapshot 读 control.limits → TypeError。
    from domain_harness.session import StandardWorkflowSession

    with pytest.raises(TypeError) as excinfo:
        StandardWorkflowSession({"maxCalls": 8, "maxSteps": 8, "maxDepth": 2}, None)
    assert str(excinfo.value) == "Cannot read properties of null (reading 'limits')"


# ---------------------------------------------------------------------------
# HYG2-A1/A2：宿主 limits 的 fail-open 与异常归属（runtime.ts:283-285、
# resource-control.ts:293-294；Node 实测 W1-W4、R0-R7）

def _clock(max_active_ms: Any, max_wall_ms: Any, max_settlement_ms: Any) -> Any:
    from domain_harness.session._resource import WorkflowClock

    return WorkflowClock(max_active_ms, max_wall_ms, max_settlement_ms)


def test_clock_null_max_wall_ms_is_rejected_not_fail_open() -> None:
    # resource-control.ts:293-294 `maxWallMs !== undefined && !valid(...)`（Node W1）：
    # 显式 null 是已提供的非法限额 → `Invalid workflow clock limit`，不得当作无 wall 放行。
    with pytest.raises(ValueError) as excinfo:
        _clock(1000, None, 1000)
    assert str(excinfo.value) == "Invalid workflow clock limit"


def test_clock_string_max_wall_ms_rejected_and_undefined_absent() -> None:
    # Node W4（'x' → RangeError）/W2（undefined → 无 wall，remaining 不带 wallMs）/W3（数值 → wallMs）。
    with pytest.raises(ValueError):
        _clock(1000, "x", 1000)
    assert "wallMs" not in _clock(1000, UNDEFINED, 1000).remaining()
    assert "wallMs" in _clock(1000, 5000, 1000).remaining()


def test_runtime_null_or_missing_limits_key_raises_v8_typeerror() -> None:
    # runtime.ts:283 `const l = control.limits` → validManagedControl :112（Node R0/R1）：
    # control={limits:null} → TypeError reading 'maxNoProgress'（null）；
    # limits 键缺失 → TypeError reading 'maxNoProgress'（undefined）。
    limits_null = _control()
    limits_null["limits"] = None
    with pytest.raises(TypeError) as e1:
        _runtime_with(limits_null)
    assert str(e1.value) == "Cannot read properties of null (reading 'maxNoProgress')"
    missing = _control()
    del missing["limits"]
    with pytest.raises(TypeError) as e2:
        _runtime_with(missing)
    assert str(e2.value) == "Cannot read properties of undefined (reading 'maxNoProgress')"


def test_runtime_control_none_raises_v8_typeerror_reading_limits() -> None:
    # runtime.ts:283（Node 批次 1 C7）：control 本身为 null → `control.limits` 读取抛 V8 同文案。
    with pytest.raises(TypeError) as excinfo:
        _runtime_with(None)  # type: ignore[arg-type]
    assert str(excinfo.value) == "Cannot read properties of null (reading 'limits')"


@pytest.mark.parametrize("removed_key", ["maxActiveMs", "maxSettlementMs", "maxWallMs"])
def test_runtime_missing_clock_keys_reach_clock_validation(removed_key: str) -> None:
    # runtime.ts:285 + resource-control.ts:293-295（Node R3/R4/R6）：缺键读出 undefined →
    # 时钟校验假 → `Invalid workflow clock limit`（maxWallMs 缺失豁免，R6 构造成功）。
    if removed_key == "maxWallMs":
        limits = dict(_control()["limits"])
        limits.pop("maxWallMs", None)
        control = _control()
        control["limits"] = limits
        assert _runtime_with(control).run_id
        return
    control = _control()
    del control["limits"][removed_key]
    with pytest.raises(ValueError) as excinfo:
        _runtime_with(control)
    assert str(excinfo.value) == "Invalid workflow clock limit"


def test_runtime_null_clock_values_reach_clock_validation() -> None:
    # Node R5/R7：maxWallMs/maxActiveMs 显式 null → `Invalid workflow clock limit`（同上，null 形态）。
    for key in ("maxWallMs", "maxActiveMs"):
        control = _control()
        control["limits"] = {**control["limits"], key: None}
        with pytest.raises(ValueError) as excinfo:
            _runtime_with(control)
        assert str(excinfo.value) == "Invalid workflow clock limit"


def test_session_run_null_max_wall_ms_fails_invalid_limit() -> None:
    # 会话入口（composition.ts:877 捕获构造期异常 → WORKFLOW_INVALID_LIMIT）；键缺失对照组
    # 见参照 session-runtime/hyg2-wallms-absent。
    from domain_harness.session import StandardWorkflowSession

    control = _control()
    control["limits"] = {**control["limits"], "maxWallMs": None}

    async def run() -> Any:
        session = StandardWorkflowSession({"maxCalls": 10**6, "maxSteps": 10**6, "maxDepth": 2}, control)
        return await session.run(lambda root: {"status": "COMPLETE", "value": 1}, {
            "goal": "g", "requiredKnowledge": [], "terminalReads": 0,
            "validate": lambda value, view: {"status": "COMPLETE", "value": None},
        })

    result = asyncio.run(run())
    assert result == {"status": "FAILED", "reason": {"code": "WORKFLOW_INVALID_LIMIT", "message": "Managed workflow did not complete"}}


# ---------------------------------------------------------------------------
# HYG2-A3：reserve_scope 的 region.knowledge 缺键/为 null（runtime.ts:549-551；Node G1-G5）

def _region_runtime() -> ManagedRuntime:
    control = _control()
    limits = {**control["limits"], "maxWork": 10**9, "maxEvents": 65536, "maxActiveScopes": 100}
    return ManagedRuntime(control, WorkflowResourceLedger(10**6, 10**6, limits))


@pytest.mark.parametrize("knowledge", [UNDEFINED, None], ids=["knowledge-missing", "knowledge-null"])
def test_reserve_scope_region_knowledge_nullish_raises_v8_typeerror(knowledge: Any) -> None:
    # runtime.ts:549 `region.knowledge.maxItems`（Node G1/G2）：knowledge 缺键 → undefined 读取、
    # 显式 null → null 读取，均抛 V8 同文案 TypeError（旧实现 KeyError / None.get AttributeError）。
    runtime = _region_runtime()
    admitted = runtime.reserve_scope(UNDEFINED, {"goal": "g", "requiredKnowledge": [], "terminalReads": 0, "validate": lambda v, view: {"status": "COMPLETE", "value": None}})
    scope = admitted["scope"]
    suffix = "undefined" if is_undefined(knowledge) else "null"
    with pytest.raises(TypeError) as excinfo:
        runtime.reserve_scope("parent", UNDEFINED, scope, UNDEFINED, UNDEFINED, {"current": lambda: True} if is_undefined(knowledge) else {"knowledge": None, "current": lambda: True})
    assert str(excinfo.value) == f"Cannot read properties of {suffix} (reading 'maxItems')"


def test_reserve_scope_region_empty_knowledge_and_missing_current_invalid() -> None:
    # Node G3/G5：knowledge={}（maxItems 缺失）与 knowledge 有效但缺 current → 都是
    # WORKFLOW_INVALID_LIMIT（不崩溃）；有效 region → admitted（G4 对照）。
    runtime = _region_runtime()
    admitted = runtime.reserve_scope(UNDEFINED, {"goal": "g", "requiredKnowledge": [], "terminalReads": 0, "validate": lambda v, view: {"status": "COMPLETE", "value": None}})
    scope = admitted["scope"]
    assert runtime.reserve_scope("parent", UNDEFINED, scope, UNDEFINED, UNDEFINED, {"knowledge": {}, "current": lambda: True}) == {"code": "WORKFLOW_INVALID_LIMIT"}
    assert runtime.reserve_scope("parent", UNDEFINED, scope, UNDEFINED, UNDEFINED, {"knowledge": {"maxItems": 4, "current": _kcurrent, "equal": lambda *a: True}}) == {"code": "WORKFLOW_INVALID_LIMIT"}
    valid_region = {"knowledge": {"maxItems": 4, "current": _kcurrent, "equal": lambda *a: True}, "current": lambda: True}
    assert "scope" in runtime.reserve_scope("parent", UNDEFINED, scope, UNDEFINED, UNDEFINED, valid_region)
