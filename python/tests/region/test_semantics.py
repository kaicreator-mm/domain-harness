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
    """RV-M01-5 寿命口径（真 ``ModelTurn``，可弱引用）：持有拿到提案时的 turn → 提案可用；
    ``del turn`` + ``gc.collect()`` 后登记表条目随之消失，带模型标记的 JSON 不再被接纳。"""
    import gc

    import domain_harness.model._wire as wire
    from domain_harness.model import ModelTurn

    root = object()
    plan = wire.begin_model_plan(root)
    raw = {"answer": 42}
    turn = ModelTurn(requestId="req-1", attempt=1, text="", json=raw)
    wire.register_model_json(turn, "run-1", "scope-1", plan)
    assert wire.is_model_json(raw) is True
    assert wire.consume_model_json(raw, "run-1", "scope-1", plan) is True
    assert wire.consumed_model_origin(raw) == {"requestId": "req-1", "attempt": 1}
    assert wire.consume_model_json(raw, "run-1", "scope-1", plan) is False  # 单次消费

    # 第二个提案：释放 turn -> 弱引用锚消失 -> 登记表条目随之消失。
    raw2 = {"answer": 43}
    turn2 = ModelTurn(requestId="req-2", attempt=1, text="", json=raw2)
    wire.register_model_json(turn2, "run-1", "scope-1", plan)
    assert wire.is_model_json(raw2) is True
    del turn2
    gc.collect()
    assert wire.is_model_json(raw2) is False
    assert wire.consume_model_json(raw2, "run-1", "scope-1", plan) is False
    assert wire.consumed_model_origin(raw2) is None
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


# ---------------------------------------------------------------- RV-W03-1/2：async refresh 时序

def _run_async_refresh_case(mode: str) -> str:
    """驱动 async refresh 三个时序变体（Node 实测基准见 rev-probes/ts_probe.mjs B/B2/A）。"""
    from .region_test_support import RegionEnv, completion
    from dh_oracle.doubles import Context
    import domain_harness.region as region_module

    ctx = Context({"log": {"name": "recording-log"}, "fx": {"name": "effect-counter"}})
    env = RegionEnv(region_module, ctx)
    env.api = region_module

    if mode == "sync-prefix":
        async def refresh(input_value: Any, root: Any, previous: Any, writer: Any) -> dict:
            a = writer["put"]("vehicle", env.integer, 7)
            if a["status"] != "COMPLETE":
                return a
            b = writer["put"]("quote", env.integer, 5)
            if b["status"] != "COMPLETE":
                return b
            return {"status": "COMPLETE", "value": {
                "changed": [],
                "dependencies": [{"key": "vehicle", "dependsOn": []}, {"key": "quote", "dependsOn": []}],
                "observations": [
                    {"key": "vehicle", "origin": "authority", "state": "known", "value": 7,
                     "source": {"id": "vehicle", "scope": "shop", "revision": "1"}},
                    {"key": "quote", "origin": "authority", "state": "known", "value": 5,
                     "source": {"id": "quote", "scope": "shop", "revision": "1"}}],
                "slotEvidence": {"vehicle": ["vehicle"], "quote": ["quote"]}}}
    elif mode == "late-put":
        async def refresh(input_value: Any, root: Any, previous: Any, writer: Any) -> dict:
            await asyncio.sleep(0)  # TS await setImmediate：真正的挂起点
            a = writer["put"]("vehicle", env.integer, 7)
            if a["status"] != "COMPLETE":
                return a
            return {"status": "COMPLETE", "value": {
                "changed": [], "dependencies": [{"key": "vehicle", "dependsOn": []}],
                "observations": [
                    {"key": "vehicle", "origin": "authority", "state": "known", "value": 7,
                     "source": {"id": "vehicle", "scope": "shop", "revision": "1"}},
                    {"key": "quote", "origin": "authority", "state": "known", "value": 5,
                     "source": {"id": "quote", "scope": "shop", "revision": "1"}}],
                "slotEvidence": {"vehicle": ["vehicle"], "quote": ["quote"]}}}
    else:  # prefix-throw：async 函数在首个 await 前抛出（JS：rejected promise -> catch -> fail()）
        async def refresh(input_value: Any, root: Any, previous: Any, writer: Any) -> dict:
            raise RuntimeError("WORKFLOW_REGION_KNOWLEDGE")

    d = env.region({
        "refresh": refresh,
        "plan": lambda view, root=None: {"status": "COMPLETE", "value": {
            "source": "native", "proposal": {
                "runId": view["runId"], "regionId": view["regionId"], "planRevision": 0,
                "factRevision": view["factRevision"], "action": "finish", "edits": []}}},
        "complete": lambda view, root=None: {"status": "COMPLETE", "value": 7}})
    s = env.session()

    async def action(root: Any) -> Any:
        return await region_module.run_workflow_region(root, d, None)

    r = asyncio.run(s.run(action, completion(lambda _v: True)))
    return "COMPLETE" if r["status"] == "COMPLETE" else str(r["reason"]["code"])


def test_async_refresh_sync_prefix_put_completes() -> None:
    """RV-W03-1：async refresh 的同步前缀 put 在写租约开启期间执行并成功（TS B 探针 COMPLETE）。"""
    assert _run_async_refresh_case("sync-prefix") == "COMPLETE"


def test_async_refresh_put_after_await_fails_slot_closed() -> None:
    """RV-W03-1 对应面：await 之后的 put 落在已关闭的写租约上 -> WORKFLOW_SLOT_CLOSED（TS B2）。"""
    assert _run_async_refresh_case("late-put") == "WORKFLOW_SLOT_CLOSED"


def test_async_refresh_sync_prefix_throw_maps_to_region_invalid() -> None:
    """RV-W03-1 细节：async 函数在首个 await 前抛出在 JS 里是 rejected promise -> .catch ->
    fail() -> e2e WORKFLOW_REGION_INVALID（Node 探针 P3 实测；不得吞成 SLOT_CLOSED）。"""
    assert _run_async_refresh_case("prefix-throw") == "WORKFLOW_REGION_INVALID"


def test_sync_refresh_throw_maps_to_slot_closed() -> None:
    """RV-W03-2：同步 refresh 抛出无 catch 穿出 write 的 execute -> 映射为
    WORKFLOW_SLOT_CLOSED（Node 探针 A / P4：FAILED/SLOT_CLOSED、trace 空）。"""
    from .region_test_support import RegionEnv, completion
    from dh_oracle.doubles import Context
    import domain_harness.region as region_module

    ctx = Context({"log": {"name": "recording-log"}, "fx": {"name": "effect-counter"}})
    env = RegionEnv(region_module, ctx)
    env.api = region_module
    d = env.region({
        "refresh": lambda input_value, root, previous, writer: (_ for _ in ()).throw(
            RuntimeError("WORKFLOW_REGION_KNOWLEDGE")),
        "plan": lambda view, root=None: {"status": "COMPLETE", "value": {
            "source": "native", "proposal": {
                "runId": view["runId"], "regionId": view["regionId"], "planRevision": 0,
                "factRevision": view["factRevision"], "action": "finish", "edits": []}}},
        "complete": lambda view, root=None: {"status": "COMPLETE", "value": 7}})
    s = env.session()

    async def action(root: Any) -> Any:
        return await region_module.run_workflow_region(root, d, None)

    r = asyncio.run(s.run(action, completion(lambda _v: True)))
    assert r["status"] == "FAILED"
    assert r["reason"]["code"] == "WORKFLOW_SLOT_CLOSED"
    assert [x for x in env.trace if x.get("kind") == "region"] == []



# ---------------------------------------------------------------- RV-W03-5：current 短路

def test_current_short_circuits_child_check(monkeypatch: Any) -> None:
    """RV-W03-5：``current()`` 按 TS ``&&`` 短路（workflow-capabilities.ts:81-82）——
    entries 不当前时不得求值 ``check_child()``（每次消耗 prepay 15 次配额之一；
    注入计数回调，变异「还原急切求值」必须让本测试失败）。"""
    import domain_harness.region._capabilities as caps
    from domain_harness.region._common import freeze

    calls = {"check": 0}

    def counting_prepay(root: Any, proofs: Any, checks: int) -> Any:
        # 合成流：prepay 完全打桩，计数 verify 恒 True（配额消耗次数是唯一观察点）。
        def counting_verify() -> bool:
            calls["check"] += 1
            return True

        return counting_verify

    captured: dict[str, Any] = {}

    async def fake_execute(root: Any, definition: Any, options: Any, binding: Any) -> dict:
        captured["binding"] = binding
        captured["definition"] = definition
        # 真实节点在 envelope.run 内把 receiveProof 转发给 runRegion；
        # 这里以同样的时序送达，使闭包里的 child_proof / check_child 就位。
        await definition["run"](None, root)
        return {"status": "COMPLETE", "value": {}}

    def fake_guard(root: Any, factory: Any) -> dict:
        return factory()

    monkeypatch.setattr(caps, "prepay_region_proofs", counting_prepay)
    monkeypatch.setattr(caps, "prepare_region_proofs",
                        lambda root, proofs: {"work": 0, "check": lambda: True})
    monkeypatch.setattr(caps, "execute_bound_node", fake_execute)
    monkeypatch.setattr(caps, "guard_bound_factory", fake_guard)

    import domain_harness.region as region_module
    from domain_harness.region._capabilities import capability_data

    minimal_definition = {
        "id": "child-def", "goal": "child", "limits": {
            "maxWork": 1000, "maxDescendantDepth": 0, "maxCandidateBytes": 64,
            "maxJsonDepth": 4, "maxJsonItems": 8, "maxNodes": 2, "maxBindings": 2,
            "maxEdits": 2, "maxProjectionBytes": 256},
        "capabilities": [], "constraints": [], "knowledge": {"maxItems": 4}, "current": True,
        "requiredKnowledge": [], "optionalKnowledge": [], "contextSlots": {}, "layout": [],
        "replay": "never"}

    def create(input_value: Any = None) -> dict:
        return {"status": "COMPLETE", "value": minimal_definition}

    cap = region_module.bind_workflow_region({
        "id": "child", "description": "child", "inputs": {}, "outputs": {},
        "input": lambda reader: {"status": "COMPLETE", "value": 0},
        "node": {"id": "child", "goal": "child", "requiredKnowledge": [],
                 "before": lambda *a: {"status": "COMPLETE", "value": None},
                 "after": lambda *a: {"status": "COMPLETE", "value": None},
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "output": lambda v, w: {"status": "COMPLETE", "value": None},
        "create": create})

    class _FakeLeases:
        def __init__(self) -> None:
            self.entries_ok = False

        def entries_current(self, entries: Any, frame: dict) -> bool:
            return self.entries_ok

    fake_leases = _FakeLeases()
    invocation: dict[str, Any] = {
        "root": object(), "leases": fake_leases, "inputs": {}, "maxBindings": 2,
        "options": {},
        "runRegion": lambda *args: args[4]({
            "frame": {"epoch": 1, "context": {"scope": "shop", "revisions": {}}},
            "knowledge": {"maxItems": 4, "current": lambda: True},
            "current": lambda: True, "sources": [], "children": [], "replayable": True,
        }) or {"status": "COMPLETE", "value": 1},
        "delegated": [cap],
    }

    async def drive() -> dict:
        from domain_harness.region._capabilities import invoke_capability

        return await invoke_capability(cap, [cap], invocation)

    outcome = asyncio.run(drive())
    # invoke 在 envelope 返回后因 staged/obligation 缺失而 fail()——本测试只关心
    # current 闭包的求值顺序，不关心 invoke 的最终结果。
    assert outcome["status"] == "FAILED"

    frame = {"epoch": 1, "context": {"scope": "shop", "revisions": {}}}
    fake_leases.entries_ok = False
    calls["check"] = 0
    assert captured["binding"].current(frame) is False
    assert calls["check"] == 0, "entries 不当前时不得消耗 check_child 配额"
    fake_leases.entries_ok = True
    calls["check"] = 0
    assert captured["binding"].current(frame) is True
    assert calls["check"] == 1


# ---------------------------------------------------------------- RV-W03-6：requiredKnowledge 缺键

def test_required_knowledge_missing_key_is_silent_missing_accepts_raises() -> None:
    """RV-W03-6：TS ``r.key`` 缺失静默为 undefined（workflow-capabilities.ts:64-65）；
    缺 ``accepts`` 抛与 V8 同文案的 ``TypeError``。"""
    import domain_harness.region as region_module

    integer = region_module.create_workflow_slot("integer", lambda v: True)

    def binding(required: Any) -> Any:
        return {
            "id": "calc", "description": "calc", "inputs": {"value": integer},
            "outputs": {"value": integer},
            "input": lambda reader: {"status": "COMPLETE", "value": 0},
            "node": {"id": "calc", "goal": "calc", "requiredKnowledge": required,
                     "before": lambda *a: {"status": "COMPLETE", "value": None},
                     "run": lambda v, root=None, view=None: {"status": "COMPLETE", "value": v},
                     "after": lambda *a: {"status": "COMPLETE", "value": None},
                     "project": lambda *a: {"effect": "none", "detail": None}},
            "output": lambda v, w: {"status": "COMPLETE", "value": None},
        }

    # 缺 key（静默 undefined）：绑定成功（nodeSnapshot 记录 UNDEFINED 哨兵）。
    region_module.bind_workflow_function(binding([{"accepts": ["authority"]}]))

    # 缺 accepts：TypeError 且文案与 V8 一致。
    with pytest.raises(TypeError) as err:
        region_module.bind_workflow_function(binding([{"key": "vehicle"}]))
    assert "r.accepts is not iterable" in str(err.value)


# ---------------------------------------------------------------- HYG4 A1/A3：requiredKnowledge 条目形态

def _run_region_with_required(required: Any, optional: Any = None) -> Any:
    """端到端：把定义的 ``requiredKnowledge``（及可选 ``optionalKnowledge``）换成给定
    条目后经 ``run_workflow_region`` 跑一次区域，返回 session outcome。"""
    from .region_test_support import RegionEnv, completion
    from dh_oracle.doubles import Context
    import domain_harness.region as region_module

    env = RegionEnv(region_module, Context({"log": {"name": "recording-log"},
                                            "fx": {"name": "effect-counter"}}))
    patch: dict[str, Any] = {"requiredKnowledge": required}
    if optional is not None:
        patch["optionalKnowledge"] = optional
    d = env.region(patch)
    s = env.session()

    async def action(root: Any) -> Any:
        return await region_module.run_workflow_region(root, d, None)

    return asyncio.run(s.run(action, completion(lambda _v: True)))


def _bind_calc_node(required: Any) -> Any:
    """能力绑定面：``bind_workflow_function`` 的 ``node.requiredKnowledge`` 给定条目。"""
    import domain_harness.region as region_module

    integer = region_module.create_workflow_slot("integer", lambda v: True)
    return region_module.bind_workflow_function({
        "id": "calc", "description": "calc", "inputs": {"value": integer},
        "outputs": {"value": integer},
        "input": lambda reader: {"status": "COMPLETE", "value": 0},
        "node": {"id": "calc", "goal": "calc", "requiredKnowledge": required,
                 "replay": "pure-read-only",
                 "before": lambda *a: {"status": "COMPLETE", "value": None},
                 "run": lambda v, root=None, view=None: {"status": "COMPLETE", "value": v},
                 "after": lambda *a: {"status": "COMPLETE", "value": None},
                 "project": lambda *a: {"effect": "none", "detail": None}},
        "output": lambda v, w: {"status": "COMPLETE", "value": None}})


@pytest.mark.parametrize("entry", [
    ["x", "y"], [], 5, "k", True, {}, {"key": 5}, {"key": "k"},
], ids=["pair-array", "empty-array", "number", "string", "bool", "missing-key",
        "key-number", "key-string"])
def test_required_knowledge_entry_fails_region_knowledge(entry: Any) -> None:
    """HYG4 A1（RV-W03-8）：TS ``workflow-region.ts:270/290`` 的 ``r.key`` 是 JS 属性
    读取——非映射条目（数组 / 原始值装箱读取）静默为 undefined，随后被 :270 重复键
    判定或 ``resolveEvidence``（INVALID_EVIDENCE）拒为 ``WORKFLOW_REGION_KNOWLEDGE``
    （Node v22.23.3，dist @7775242a，逐形态实测）。旧实现 ``r.get("key")`` 对非映射
    条目抛 AttributeError → 被收敛成 ``WORKFLOW_REGION_INVALID``（缺陷）；映射条目
    （missing-key / key-number / key-string）是对照组，基线即 KNOWLEDGE。"""
    r = _run_region_with_required([entry])
    assert r["status"] == "FAILED"
    assert r["reason"]["code"] == "WORKFLOW_REGION_KNOWLEDGE"


def test_required_knowledge_nullish_entry_fails_region_invalid() -> None:
    """HYG4 A1：TS ``r.key`` 对 ``null`` / ``undefined`` 条目抛裸 ``TypeError``
    （``Cannot read properties of null/undefined (reading 'key')``），被
    ``regionOperation`` 的 catch 收敛为 ``WORKFLOW_REGION_INVALID``（Node 实测）；
    Python 按本模块「V8 同文案 TypeError」约定抛同款异常，失败码一致。"""
    from domain_harness.base._sentinel import UNDEFINED

    for entry in (None, UNDEFINED):
        r = _run_region_with_required([entry])
        assert r["status"] == "FAILED"
        assert r["reason"]["code"] == "WORKFLOW_REGION_INVALID"


@pytest.mark.parametrize("entry", [["x", "y"], None, 5, {}],
                         ids=["pair-array", "null-entry", "number-5", "missing-key-object"])
def test_optional_knowledge_entry_forms_with_empty_required(entry: Any) -> None:
    """RV-HYG4-5（HYG5 D）：``optionalKnowledge`` 条目形态镜像——required 为空使
    optional 键语义可达（required(2)+optional(1) 超 ``knowledge.maxItems`` 会在定义门
    先拒，不可达）。Node 22.23.3 / dist @7775242a 实测（requiredKnowledge: []）：
    ``null`` 条目 → ``WORKFLOW_REGION_INVALID``（``r.key`` 的裸 TypeError 收敛），其余
    （对数组 / 数值 / 缺键对象）→ ``WORKFLOW_REGION_KNOWLEDGE``，与空 optional 对照组
    同码；候选两端一致（optional_py 探针 6 行逐项一致，含对照组）。"""
    r = _run_region_with_required([], [entry])
    expected_code = "WORKFLOW_REGION_INVALID" if entry is None else "WORKFLOW_REGION_KNOWLEDGE"
    assert r["status"] == "FAILED"
    assert r["reason"]["code"] == expected_code


def test_required_knowledge_earlier_gates_unchanged() -> None:
    """HYG4 A1 对照组：更早的门不变——条目总数超 ``knowledge.maxItems`` 在定义门
    ``fail()``（``WORKFLOW_REGION_INVALID``）；重复 key 在 :270 判
    ``WORKFLOW_REGION_KNOWLEDGE``（两端 Node 实测一致）。"""
    over = _run_region_with_required([
        {"key": "a", "accepts": ["authority"]}, {"key": "b", "accepts": ["authority"]},
        {"key": "c", "accepts": ["authority"]}])
    assert over["status"] == "FAILED"
    assert over["reason"]["code"] == "WORKFLOW_REGION_INVALID"
    dup = _run_region_with_required([
        {"key": "vehicle", "accepts": ["authority"]}, {"key": "vehicle", "accepts": ["authority"]}])
    assert dup["status"] == "FAILED"
    assert dup["reason"]["code"] == "WORKFLOW_REGION_KNOWLEDGE"


def test_node_snapshot_entry_nullish_throws_v8_message() -> None:
    """HYG4 A1：``nodeSnapshot``（workflow-capabilities.ts:64-65）先读条目的 ``r.key``
    ——``null`` / ``undefined`` 抛 V8 同文案 ``TypeError``（Node v22.23.3 实测文案）；
    旧实现 ``r.get`` 抛 AttributeError（缺陷）。"""
    import domain_harness.region as region_module
    from domain_harness.base._sentinel import UNDEFINED

    with pytest.raises(TypeError) as err:
        _bind_calc_node([None])
    assert str(err.value) == "Cannot read properties of null (reading 'key')"
    with pytest.raises(TypeError) as err:
        _bind_calc_node([UNDEFINED])
    assert str(err.value) == "Cannot read properties of undefined (reading 'key')"


@pytest.mark.parametrize("entry", [["x", "y"], [], 5, "k", True],
                         ids=["pair-array", "empty-array", "number", "string", "bool"])
def test_node_snapshot_non_mapping_entry_accepts_not_iterable(entry: Any) -> None:
    """HYG4 A1：条目为非映射原始值 / 数组时 ``r.key`` 静默为 undefined，随后
    ``[...r.accepts]``（``accepts`` 同样缺失）抛 V8 同文案 ``r.accepts is not
    iterable``（Node 实测）；旧实现抛 AttributeError（缺陷）。"""
    with pytest.raises(TypeError) as err:
        _bind_calc_node([entry])
    assert str(err.value) == "r.accepts is not iterable"


@pytest.mark.parametrize("entry", [{}, {"key": 5}, {"key": "k"}],
                         ids=["missing-accepts", "key-number", "key-string"])
def test_node_snapshot_mapping_entry_missing_accepts(entry: Any) -> None:
    """HYG4 A1 对照组：映射条目缺 ``accepts`` 抛 V8 同文案 ``TypeError``（基线行为
    不变，Node 实测同文案）。"""
    with pytest.raises(TypeError) as err:
        _bind_calc_node([entry])
    assert str(err.value) == "r.accepts is not iterable"


def test_node_snapshot_valid_entry_binds() -> None:
    """HYG4 A1 对照组：``{"key": ..., "accepts": [...]}`` 正常绑定（Node 实测同路径）。"""
    cap = _bind_calc_node([{"key": "k", "accepts": ["authority"]}])
    assert cap["id"] == "calc"


@pytest.mark.parametrize("accepts", [None, 5, True, {}, (lambda: 0)],
                         ids=["null", "number", "bool", "plain-object", "function"])
def test_node_snapshot_accepts_non_iterable_forms(accepts: Any) -> None:
    """HYG4 A3（RV-W03-10）：``[...r.accepts]``（workflow-capabilities.ts:65）对
    ``null`` / ``undefined`` / 原始值 / JS 普通对象 / 函数一律抛 V8 同文案
    ``TypeError``（Node v22.23.3 逐形态实测；成员表达式报 ``r.accepts is not
    iterable``）。JS 普通对象（Python ``dict``）不可迭代——旧实现 ``list({})``
    静默绑定为空集（缺陷）。"""
    with pytest.raises(TypeError) as err:
        _bind_calc_node([{"key": "k", "accepts": accepts}])
    assert str(err.value) == "r.accepts is not iterable"


@pytest.mark.parametrize("accepts,expected", [
    ("ab", ("a", "b")), ("a\U0001f600b", ("a", "\U0001f600", "b")),
    ([], ()), ([1], (1,)), ((1, 2), (1, 2)), ({7}, (7,)), (frozenset({9}), (9,)),
], ids=["string", "astral-string", "empty-array", "array", "tuple", "set", "frozenset"])
def test_node_snapshot_accepts_iterable_forms_expand_like_js(accepts: Any, expected: Any) -> None:
    """HYG4 A3 对照组：可迭代值按 JS 展开语义逐项展开——字符串按码点（``[...'ab']``
    → ``['a','b']``、星形面字符单元素，Node 实测 direct-spread），list / tuple /
    set / frozenset 逐项。"""
    from domain_harness.region._capabilities import node_snapshot

    _bind_calc_node([{"key": "k", "accepts": accepts}])
    snap = node_snapshot({"id": "calc", "requiredKnowledge": [{"key": "k", "accepts": accepts}]})
    item = snap["requiredKnowledge"][0]
    assert item["key"] == "k"
    assert tuple(item["accepts"]) == expected


# ---------------------------------------------------------------- Validation (e)：被拒 edit 原子性

def test_rejected_edit_leaves_node_table_unchanged(monkeypatch: Any) -> None:
    """Validation (e) 白盒：edit 是副本提交（TS workflow-region.ts:361 ``[...this.#nodes]``，
    commit 只在 region_operation 的当前性/交付检查全过之后执行）；admit 拒绝后区域的
    节点表与编辑前逐项相同（原子性是实现不变量，允许内省 ``_nodes``）。"""
    from .region_test_support import RegionEnv, completion, capability
    from dh_oracle.doubles import Context
    import domain_harness.region as region_module
    import domain_harness.region._region as region_mod

    captured: list[Any] = []
    real_init = region_mod.Region.__init__

    def traced_init(self: Any, *args: Any, **kwargs: Any) -> None:
        real_init(self, *args, **kwargs)
        captured.append(self)

    monkeypatch.setattr(region_mod.Region, "__init__", traced_init)

    ctx = Context({"log": {"name": "recording-log"}, "fx": {"name": "effect-counter"}})
    env = RegionEnv(region_module, ctx)
    env.api = region_module
    read = capability(env, "read", lambda v: v + 1)
    double = capability(env, "double", lambda v: v * 2)
    asked = {"flag": False}

    def plan(view: Any, root: Any = None) -> dict:
        accepted_read = any(n["definitionId"] == "read" and n["state"] == "accepted"
                            for n in view["progress"])
        if not asked["flag"] and accepted_read:
            asked["flag"] = True
            return {"status": "COMPLETE", "value": {
                "source": "native", "proposal": {
                    "runId": view["runId"], "regionId": view["regionId"],
                    "planRevision": view.get("planRevision") or 0,
                    "factRevision": view["factRevision"], "action": "continue",
                    "edits": [{"kind": "insert", "gap": "flex",
                               "node": {"alias": "b", "capability": "double",
                                        "input": {"value": {"kind": "literal", "value": 1}}}}]}}}
        return {"status": "COMPLETE", "value": {
            "source": "native", "proposal": {
                "runId": view["runId"], "regionId": view["regionId"],
                "planRevision": view.get("planRevision") or 0,
                "factRevision": view["factRevision"], "action": "continue", "edits": []}}}

    d = env.region({
        "capabilities": [read, double],
        "layout": [
            {"kind": "anchor", "id": "read",
             "node": {"alias": "a", "capability": "read",
                      "input": {"value": {"kind": "context", "slot": "quote"}}}},
            {"kind": "gap", "id": "flex", "templates": [], "seed": []}],
        "plan": plan,
        "admit": lambda view, proposal: (
            {"status": "REJECT", "reason": {"code": "DOMAIN_DENIED", "message": "domain denied"}}
            if proposal["edits"] else {"status": "COMPLETE", "value": None}),
        "complete": lambda view, root=None: {"status": "COMPLETE", "value": 1}})
    s = env.session()

    async def action(root: Any) -> Any:
        return await region_module.run_workflow_region(root, d, None)

    r = asyncio.run(s.run(action, completion(lambda _v: True)))
    assert r["status"] == "FAILED"
    assert r["reason"]["code"] == "WORKFLOW_EDIT_POLICY"

    assert len(captured) == 1, "本用例只有一个区域实例"
    region = captured[0]
    aliases = [n["node"]["alias"] for n in region._nodes]
    assert len(region._nodes) == 1, f"被拒 edit 不得留下部分应用：{aliases}"
    node = region._nodes[0]
    assert node["capability"]["id"] == "read"
    assert node["state"] == "accepted"
    assert node["attempt"] == 1
    assert region._revision == 0
