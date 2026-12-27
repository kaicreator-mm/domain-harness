"""W03 语义/行为测试：CTRL-ERR-10 勘误、ECMAScript trim/UTF-16 边界、undefined≠null、
内部入口、M01 提案寿命口径；每条关键断言都能识别一个错误实现（变异自证见任务汇报）。"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest
from dh_oracle.tagged import JsBigInt

from domain_harness.region._slots import SlotLeaseScope
from domain_harness.region._common import _JS_TRIM_CHARS

FAIL_DEFAULT_SLOT = "WORKFLOW_SLOT_INVALID"
FAIL_DEFAULT_BINDING = "WORKFLOW_BINDING_INVALID"


class _CandidateError(Exception):
    """捕获候选抛出的任意同步业务异常（message 即合同停止码）。"""


def _expect_error(fn: Any, code: str) -> None:
    """候选同步异常断言：必须抛出且 message 恰为 ``code``（TS ``new Error(code)``）。"""
    try:
        fn()
    except Exception as error:
        assert str(error) == code, f"expected {code}, got {type(error).__name__}: {error}"
        return
    raise AssertionError(f"expected sync error {code}, but the call returned normally")



def _slot_env(epoch: int = 1) -> Any:
    frame = {"epoch": epoch, "context": {"scope": "shop",
                                         "revisions": {"authority": "1"}, "asOf": 1}}
    return frame, SlotLeaseScope(lambda: frame)


def test_epoch_zero_is_valid_and_non_integer_throws() -> None:
    """CTRL-ERR-10：``valid(n, max)`` 是「非负安全整数」，epoch = 0 合法；1.5 抛 CURRENTNESS。"""
    frame, leases = _slot_env(epoch=0)
    slot = _make_slot("count")
    staged = leases.write({"count": slot}, 1, lambda w: w["put"]("count", slot, JsBigInt(1)))
    assert staged["status"] == "COMPLETE"
    resolution = _resolution(frame, ["quantity"])
    entries = leases.context_entries(staged["value"], {"count": ["quantity"]}, resolution)
    assert entries["status"] == "COMPLETE"

    def read(reader: Any) -> Any:
        return reader["read"]("count", slot)

    outcome = leases.read({"count": slot}, entries["value"], 1, read)
    assert outcome["status"] == "COMPLETE"
    assert outcome["value"] == JsBigInt(1)

    bad_frame = {"epoch": 1.5, "context": {"scope": "shop", "revisions": {}, "asOf": 1}}
    bad_leases = SlotLeaseScope(lambda: bad_frame)
    _expect_error(lambda: bad_leases.view_lease({}, 8, lambda fn: fn()),
                  "WORKFLOW_SLOT_CURRENTNESS")


def _make_slot(name: str) -> Any:
    import domain_harness.region as region_module

    return region_module.create_workflow_slot(name, lambda v: isinstance(v, int) and not isinstance(v, bool))


def _resolution(frame: dict, keys: list[str]) -> Any:
    from domain_harness.decision import resolve_evidence

    return resolve_evidence(
        [{"key": key, "accepts": ["authority"]} for key in keys],
        [{"key": key, "origin": "authority", "state": "known", "value": key,
          "source": {"id": "authority", "scope": frame["context"]["scope"], "revision": "1",
                      "validity": {"from": 0, "until": 5}}} for key in keys],
        frame["context"], {"equal": lambda a, b: a is b}, 16,
    )


# ---------------------------------------------------------------- CTRL-ERR-10 入口

def test_run_declared_workflow_region_definition_validation_is_plain_failed() -> None:
    """CTRL-ERR-10：内部入口的定义校验失败直接返回 FAILED / WORKFLOW_REGION_INVALID。"""
    from domain_harness.session import StandardWorkflowSession
    from domain_harness.region._region import run_declared_workflow_region

    limits = {"maxWork": 1000, "maxDescendantDepth": 0, "maxCandidateBytes": 0, "maxJsonDepth": 0,
              "maxJsonItems": 0, "maxNodes": 0, "maxBindings": 0, "maxEdits": 0, "maxProjectionBytes": 0}
    bad = {
        "id": "region", "goal": "goal", "limits": limits, "capabilities": [], "constraints": [],
        "knowledge": {"maxItems": 4, "equal": lambda a, b: a is b, "current": lambda: {"epoch": 1,
                                                                                           "context": {"scope": "shop", "revisions": {}}}},
        "current": lambda: True, "requiredKnowledge": [], "optionalKnowledge": [],
        "contextSlots": {}, "layout": [], "replay": "never",
        "refresh": lambda *a: {"status": "COMPLETE", "value": None},
        "plan": lambda *a: {"status": "COMPLETE", "value": None},
        "admit": lambda *a: {"status": "COMPLETE", "value": None},
        "canSkip": lambda *a: {"status": "COMPLETE", "value": None},
        "canRebind": lambda *a: {"status": "COMPLETE", "value": None},
        "complete": lambda *a: {"status": "COMPLETE", "value": 1},
    }
    s = StandardWorkflowSession({"maxCalls": 20, "maxSteps": 30, "maxDepth": 2}, {
        "limits": {"maxWork": 30000000, "maxEvents": 40, "maxActiveScopes": 8, "maxActiveMs": 30000,
                    "maxSettlementMs": 2000, "maxNoProgress": 3},
        "knowledge": {"maxItems": 4, "equal": lambda a, b: a is b,
                      "current": lambda: {"epoch": 1, "context": {"scope": "shop", "revisions": {}}}},
        "current": lambda: True})
    outcome = asyncio.run(s.run(lambda root: run_declared_workflow_region(root, bad, None, "occ-1"),
                                {"goal": "g", "requiredKnowledge": [], "terminalReads": 0,
                                 "validate": lambda value, view=None: {"status": "COMPLETE", "value": None}}))
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "WORKFLOW_REGION_INVALID"


def test_model_wire_seams_are_internal_only() -> None:
    """模型标记走 ``model._wire`` 的等价内部入口（不是根导出，也不在 region 包命名空间）。"""
    import domain_harness
    import domain_harness.model._wire as wire
    import domain_harness.region as region_module

    for name in ("begin_model_plan", "end_model_plan", "model_plan", "register_model_json",
                 "is_model_json", "consume_model_json", "consumed_model_origin"):
        assert callable(getattr(wire, name))
        assert not hasattr(region_module, name), f"{name} must stay internal"
        assert not hasattr(domain_harness, name)


# ---------------------------------------------------------------- ECMAScript trim / UTF-16

def test_slot_name_rejects_js_trim_whitespace_only_names() -> None:
    """U+FEFF 属 ECMAScript trim 空白（≠ Python strip 的超集差集）；纯 \\ufeff 名非法。"""
    import domain_harness.region as region_module

    _expect_error(lambda: region_module.create_workflow_slot("\ufeff", lambda v: True),
                  FAIL_DEFAULT_SLOT)


def test_slot_name_accepts_chars_python_strip_would_remove() -> None:
    """U+0085 与 U+001C–U+001F 是 Python ``strip()`` 空白但**不是** ECMAScript trim 空白：
    JS 口径下它们是合法的非空名字（改回 ``strip()`` 即失败）。"""
    import domain_harness.region as region_module

    for name in ("\u0085", "\u001c", "\u001d", "\u001e", "\u001f"):
        slot = region_module.create_workflow_slot(name, lambda v: True)
        assert slot["id"] == name


def test_slot_name_byte_limit_counts_utf8_bytes_not_codepoints() -> None:
    """上限按 UTF-8 字节（Buffer.byteLength）：32 个 emoji = 128 字节合法，33 个 = 132 字节非法。"""
    import domain_harness.region as region_module

    ok = region_module.create_workflow_slot("\U0001f600" * 32, lambda v: True)
    assert len(ok["id"]) == 32
    _expect_error(lambda: region_module.create_workflow_slot("\U0001f600" * 33, lambda v: True),
                  FAIL_DEFAULT_SLOT)


def test_goal_limit_counts_utf16_units_not_codepoints() -> None:
    """``goal.length`` 按 UTF-16 码元（``domain_harness.base._utf.utf16_length``）：
    600 个非 BMP emoji = 1200 码元 > 1024 → 区域拒绝；600 个 BMP 字符 = 600 码元 → 正常
    （改回 ``len()`` 即失败）。"""
    from .region_test_support import RegionEnv, completion, capability, CONTROL, LIMITS
    from dh_oracle.doubles import Context
    import domain_harness.region as region_module

    async def run_case(goal: str) -> str:
        ctx = Context({"log": {"name": "recording-log"}, "fx": {"name": "effect-counter"}})
        env = RegionEnv(region_module, ctx)
        env.api = region_module
        read = capability(env, "read", lambda v: v + 1)
        d = env.region({
            "goal": goal, "capabilities": [read], "layout": [],
            "plan": lambda view, root=None: {"status": "COMPLETE", "value": {
                "source": "native", "proposal": {
                    "runId": view["runId"], "regionId": view["regionId"], "planRevision": 0,
                    "factRevision": view["factRevision"], "action": "finish", "edits": []}}},
            "complete": lambda view, root=None: {"status": "COMPLETE", "value": 1}})
        s = env.session()

        async def action(root: Any) -> Any:
            return await region_module.run_workflow_region(root, d, None)

        r = await s.run(action, completion(lambda _v: True))
        return "COMPLETE" if r["status"] == "COMPLETE" else str(r["reason"]["code"])

    assert asyncio.run(run_case("a" * 600)) == "COMPLETE"
    assert asyncio.run(run_case("\U0001f600" * 600)) == "WORKFLOW_REGION_INVALID"


def test_proposal_slot_name_trim_and_danger_names() -> None:
    """``slotName``：JS trim 口径 + 危险名拒绝（``__proto__``/``constructor``/``prototype``）。"""
    from domain_harness.region._proposal import _slot_name
    from domain_harness.region._proposal import _ProposalError

    assert _slot_name("\u0085") == "\u0085"
    with pytest.raises(_ProposalError):
        _slot_name("\ufeff")
    for danger in ("__proto__", "constructor", "prototype"):
        with pytest.raises(_ProposalError):
            _slot_name(danger)


def test_module_private_js_trim_chars_not_imported_cross_module() -> None:
    """模块私有 ``_JS_TRIM_CHARS``：region 不跨模块导入 database/decision 的空白集合。"""
    import re
    from pathlib import Path

    src_dir = Path(__file__).resolve().parents[2] / "src" / "domain_harness" / "region"
    for source in src_dir.glob("*.py"):
        text = source.read_text(encoding="utf-8")
        assert not re.search(r"from domain_harness\.(database|decision).*import.*TRIM", text), (
            f"{source.name} must define its own ECMAScript trim set"
        )
    assert "\ufeff" in _JS_TRIM_CHARS and "\u0085" not in _JS_TRIM_CHARS
    assert "\u001c" not in _JS_TRIM_CHARS


# ---------------------------------------------------------------- undefined ≠ null

def test_binding_model_null_is_rejected_while_absent_is_fine() -> None:
    """TS ``binding.model === undefined`` 只豁免缺失；显式 ``null`` 走自己的路径（抛 TypeError）。"""
    import domain_harness.region as region_module

    def base(model_extra: dict[str, Any] | None = None) -> dict[str, Any]:
        integer = region_module.create_workflow_slot("integer", lambda v: True)
        binding: dict[str, Any] = {
            "id": "calc", "description": "calc", "inputs": {"value": integer},
            "outputs": {"value": integer},
            "input": lambda reader: {"status": "COMPLETE", "value": 0},
            "node": {"id": "calc", "goal": "calc", "requiredKnowledge": [],
                     "before": lambda *a: {"status": "COMPLETE", "value": None},
                     "run": lambda v, root=None, view=None: {"status": "COMPLETE", "value": v},
                     "after": lambda *a: {"status": "COMPLETE", "value": None},
                     "project": lambda *a: {"effect": "none", "detail": None}},
            "output": lambda v, w: {"status": "COMPLETE", "value": None},
        }
        if model_extra is not None:
            binding["model"] = model_extra
        return binding

    # 缺失（键不带）→ 合法
    region_module.bind_workflow_function(base())
    # 显式 null（键带、值为 JSON null）→ TS binding.model.schema 读取处抛 TypeError
    null_model = base()
    null_model["model"] = None
    with pytest.raises(TypeError):
        region_module.bind_workflow_function(null_model)


def test_node_proposal_initial_null_requires_region_capability() -> None:
    """TS ``o.initial === undefined`` 只豁免缺失：显式 ``initial: null`` 走自己的路径
    （``list(null)`` 在 nodeProposal 解析处拒绝），区域以 INVALID 失败；缺失则正常完成
    （键缺失与值为 null 各配一条用例）。"""
    from .region_test_support import RegionEnv, completion, capability
    from dh_oracle.doubles import Context
    import domain_harness.region as region_module

    async def run_case(with_null_initial: bool) -> str:
        from .region_test_support import accepted as view_accepted, id_of, result as plan_result

        ctx = Context({"log": {"name": "recording-log"}, "fx": {"name": "effect-counter"}})
        env = RegionEnv(region_module, ctx)
        env.api = region_module
        read = capability(env, "read", lambda v: v)
        node: dict[str, Any] = {"alias": "a", "capability": "read",
                                "input": {"value": {"kind": "context", "slot": "quote"}}}
        if with_null_initial:
            node["initial"] = None
        d = env.region({
            "capabilities": [read],
            "layout": [{"kind": "anchor", "id": "read", "node": node}],
            "plan": lambda view, root=None: plan_result(
                view, "finish" if view_accepted(view, "read") else "continue"),
            "complete": lambda view, root=None: view["reader"]["read"](
                f"{id_of(view, 'read')}/value", env.integer)})
        s = env.session()

        async def action(root: Any) -> Any:
            return await region_module.run_workflow_region(root, d, None)

        r = await s.run(action, completion(lambda _v: True))
        return "COMPLETE" if r["status"] == "COMPLETE" else str(r["reason"]["code"])

    assert asyncio.run(run_case(False)) == "COMPLETE"
    assert asyncio.run(run_case(True)) == "WORKFLOW_REGION_INVALID"


def test_model_turn_lifetime_held_turn_keeps_proposal_usable() -> None:
    """RV-M01-5 寿命口径：持有拿到提案时的 ``ModelTurn`` 对象时，正常路径可用（正常路径钉住）。"""
    import domain_harness.model._wire as wire

    root = object()
    plan = wire.begin_model_plan(root)
    raw = {"answer": 42}
    turn = {"json": raw, "requestId": "req-1", "attempt": 1}
    wire.register_model_json(turn, "run-1", "scope-1", plan)
    assert wire.is_model_json(raw) is True
    assert wire.consume_model_json(raw, "run-1", "scope-1", plan) is True
    assert wire.consumed_model_origin(raw) == {"requestId": "req-1", "attempt": 1}
    assert wire.consume_model_json(raw, "run-1", "scope-1", plan) is False  # 单次消费
    wire.end_model_plan(root, plan)


# ---------------------------------------------------------------- 租约语义细钉

def test_view_lease_limit_throws_while_read_limit_returns_outcome() -> None:
    """笔记 #7/#8：viewLease 的超限是**抛** WORKFLOW_SLOT_LIMIT；read 的 reader.read 超限
    在回调内返回 FAILED WORKFLOW_SLOT_LIMIT，而 read 的整体 Outcome 收敛为 CURRENTNESS。"""
    frame, leases = _slot_env()
    slot = _make_slot("count")
    staged = leases.write({"count": slot}, 1, lambda w: w["put"]("count", slot, 1))
    assert staged["status"] == "COMPLETE"
    resolution = _resolution(frame, ["quantity"])
    entries = leases.context_entries(staged["value"], {"count": ["quantity"]}, resolution)
    assert entries["status"] == "COMPLETE"

    _expect_error(lambda: leases.view_lease(entries["value"], 0, lambda fn: fn()),
                  "WORKFLOW_SLOT_LIMIT")

    second_read: dict[str, Any] = {}

    def read_twice(reader: Any) -> Any:
        first = reader["read"]("count", slot)
        if first["status"] != "COMPLETE":
            return first
        second_read["outcome"] = reader["read"]("count", slot)
        return first

    outcome = leases.read({"count": slot}, entries["value"], 1, read_twice)
    assert second_read["outcome"]["status"] == "FAILED"
    assert second_read["outcome"]["reason"]["code"] == "WORKFLOW_SLOT_LIMIT"
    assert outcome["status"] == "FAILED"
    assert outcome["reason"]["code"] == "WORKFLOW_SLOT_CURRENTNESS"


def test_guard_reentry_maps_to_closed_in_outer_execute() -> None:
    """笔记 #9：内层 REENTRY 置 violated，外层 execute 把 violated 映射为 WORKFLOW_SLOT_CLOSED。"""
    frame, leases = _slot_env()
    count = _make_slot("count")
    inner: dict[str, Any] = {}

    def guard(v: Any) -> bool:
        inner["outcome"] = leases.write({"count": count}, 1, lambda w: w["put"]("count", count, 1))
        return True

    reentry = _make_slot("reentry")
    # 用自定义守卫的 slot 触发重入
    import domain_harness.region as region_module

    reentry = region_module.create_workflow_slot("reentry", guard)
    outer = leases.write({"reentry": reentry}, 1, lambda w: w["put"]("reentry", reentry, 1))
    assert inner["outcome"]["status"] == "FAILED"
    assert inner["outcome"]["reason"]["code"] == "WORKFLOW_SLOT_REENTRY"
    assert outer["status"] == "FAILED"
    assert outer["reason"]["code"] == "WORKFLOW_SLOT_CLOSED"


def test_stage_is_one_shot_and_result_entries_consumes() -> None:
    """stage 一次性：取出即删除；第二次 contextEntries / resultEntries 必须失败。"""
    frame, leases = _slot_env()
    count = _make_slot("count")
    staged = leases.write({"count": count}, 1, lambda w: w["put"]("count", count, 1))
    assert staged["status"] == "COMPLETE"
    resolution = _resolution(frame, ["quantity"])
    first = leases.context_entries(staged["value"], {"count": ["quantity"]}, resolution)
    assert first["status"] == "COMPLETE"
    second = leases.context_entries(staged["value"], {"count": ["quantity"]}, resolution)
    assert second["status"] == "FAILED"
    assert second["reason"]["code"] == FAIL_DEFAULT_SLOT

    stage_two = leases.write({"count": count}, 1, lambda w: w["put"]("count", count, 2))
    assert stage_two["status"] == "COMPLETE"
    inputs = first["value"]
    result_first = leases.result_entries(stage_two["value"], inputs, resolution)
    assert result_first["status"] == "COMPLETE"
    result_second = leases.result_entries(stage_two["value"], inputs, resolution)
    assert result_second["status"] == "FAILED"


def test_frozen_records_refuse_mutation() -> None:
    """TS ``Object.freeze`` 的 Python 表达（``_Frozen``）：写入抛 TypeError；身份哈希可入集合。"""
    from domain_harness.region._common import _Frozen, freeze, is_frozen

    slot = _make_slot("count")
    assert is_frozen(slot)
    with pytest.raises(TypeError):
        slot["id"] = "forged"  # type: ignore[index]
    entry = freeze({"slot": slot, "value": 1})
    assert isinstance(entry, _Frozen)
    assert hash(entry) == id(entry)
    assert {entry, entry} == {entry}  # 身份集合去重
    assert _Frozen({"a": 1}) == {"a": 1}  # 值比较仍是 dict 语义


def test_js_number_same_value_distinguishes_zero_and_nan() -> None:
    """``Object.is``：NaN 与 NaN 相等、0 与 -0 不等（``sameSource`` 的值比较口径）。"""
    from domain_harness.region._common import same_value

    assert same_value(float("nan"), float("nan")) is True
    assert same_value(0.0, -0.0) is False
    assert same_value(1, 1.0) is True          # JS number 单一类型
    assert same_value(JsBigInt(1), 1) is False  # bigint ≠ number
    assert same_value("x", "x") is True
    assert same_value({}, {}) is False          # 对象按身份
    obj: dict[str, int] = {"a": 1}
    assert same_value(obj, obj) is True


def test_capability_identity_is_object_identity_not_name() -> None:
    """能力身份按对象同一性；同名不同对象互不相同，伪造副本未登记。"""
    import domain_harness.region as region_module
    from domain_harness.region._capabilities import capability_data

    integer = region_module.create_workflow_slot("integer", lambda v: True)

    def build() -> Any:
        return region_module.bind_workflow_function({
            "id": "calc", "description": "calc", "inputs": {"value": integer},
            "outputs": {"value": integer},
            "input": lambda reader: {"status": "COMPLETE", "value": 0},
            "node": {"id": "calc", "goal": "calc", "requiredKnowledge": [],
                     "before": lambda *a: {"status": "COMPLETE", "value": None},
                     "run": lambda v, root=None, view=None: {"status": "COMPLETE", "value": v},
                     "after": lambda *a: {"status": "COMPLETE", "value": None},
                     "project": lambda *a: {"effect": "none", "detail": None}},
            "output": lambda v, w: {"status": "COMPLETE", "value": None},
        })

    first = build()
    second = build()
    assert first is not second
    assert first["id"] == second["id"] == "calc"
    assert capability_data(first) is not None
    assert capability_data(second) is not None
    assert capability_data(dict(first)) is None  # 伪造副本未登记
