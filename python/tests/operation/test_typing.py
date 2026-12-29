"""D02 类型样例：TypedDict 合同（OperationIntent）、Protocol 形态与 ``assert_type`` 样例。

只使用 Python 3.12 与 3.13 都成立的标准库 API（独立验证的 3.12 门禁：无
3.13 专有的 typing 能力）。
"""
from __future__ import annotations

import inspect
import typing
from typing import Any, Callable, Protocol, assert_type, get_type_hints, runtime_checkable

from domain_harness.codec import DurableRebindManifest, DurableStoreLimits, OperationRef

from ._support import _Root, build_adapter


@runtime_checkable
class OperationRunner(Protocol):
    """TS ``OperationRunner`` 类型别名（durable-operation.ts:45）的形态样例：
    ``(slot, input, adapter) => Awaitable[Outcome]``。"""

    def __call__(self, slot: str, input: Any, adapter: Any) -> Any: ...


def _operation_module():
    import domain_harness.operation as operation_mod

    return operation_mod


def test_operation_intent_is_typeddict_with_exact_ts_members() -> None:
    """``OperationIntent``（durable-operation.ts:9-11）是 TypedDict：六个必填键、键名保持
    TS 原样、无可选键。"""
    operation_mod = _operation_module()
    intent = operation_mod.OperationIntent
    assert typing.is_typeddict(intent)
    assert set(intent.__required_keys__) == {
        "ref", "input", "descriptor", "descriptorJson", "descriptorDigest", "descriptorCodec",
    }
    assert set(intent.__optional_keys__) == set()
    hints = get_type_hints(intent, include_extras=True)
    assert set(hints) == set(intent.__required_keys__)
    assert hints["ref"] is OperationRef
    for field_type in hints.values():
        assert field_type is not None and field_type is not type(None)


def test_function_annotations_resolve_and_mirror_ts_signatures() -> None:
    """函数注解在运行时可解析（模块未用 ``from __future__ import annotations`` 也可求值），
    形参名与 TS 签名逐位对应。"""
    operation_mod = _operation_module()

    intent_hints = get_type_hints(operation_mod.operation_intent)
    assert list(inspect.signature(operation_mod.operation_intent).parameters) == [
        "manifest", "root_id", "occurrence_id", "slot", "input", "adapter", "p"]
    assert intent_hints["manifest"] is DurableRebindManifest
    assert intent_hints["p"] is DurableStoreLimits
    assert "return" in intent_hints

    classify_hints = get_type_hints(operation_mod.classify_operation)
    assert list(inspect.signature(operation_mod.classify_operation).parameters) == [
        "adapter", "original", "outcome", "p"]
    assert "return" in classify_hints

    execute_hints = get_type_hints(operation_mod.execute_durable_operation)
    assert list(inspect.signature(operation_mod.execute_durable_operation).parameters) == [
        "root", "operation_slot", "input", "adapter"]
    assert "return" in execute_hints

    attach_hints = get_type_hints(operation_mod.attach_durable_operations)
    assert list(inspect.signature(operation_mod.attach_durable_operations).parameters) == [
        "root", "runner"]
    assert "return" in attach_hints


def test_assert_type_samples_on_real_calls() -> None:
    """对真实调用结果做 ``assert_type`` 样例（静态口径）并配运行时 isinstance 断言。"""
    operation_mod = _operation_module()
    from domain_harness.codec import default_durable_store_limits

    limits = default_durable_store_limits()
    adapter = build_adapter({
        "providerId": "prov-1", "adapterId": "adapter-1", "adapterPin": "pin-1",
        "replay": "never",
        "input": {"id": "op-input-v1", "version": 1, "mode": "identity"},
        "descriptor": {"id": "op-desc-v1", "version": 1, "mode": "identity"},
        "output": {"id": "op-out-v1", "version": 1, "mode": "identity"},
        "resourceNamespace": "ns-1", "resourceKey": "key-1",
        "descriptorValue": {"entity": "ticket", "op": "create"},
        "classify": {"mode": "committed", "receipt": "receipt-1"},
    })
    real_manifest = DurableRebindManifest.declare(lambda registry: registry.operation(adapter))
    reply = operation_mod.operation_intent(real_manifest, "run-1", "occ-1", "slot-1",
                                           {"amount": 7}, adapter, limits)
    assert_type(reply, dict)
    assert isinstance(reply, dict) and reply["kind"] == "accepted"

    async def runner(slot: str, input: Any, runner_adapter: Any) -> dict[str, Any]:
        return {"status": "COMPLETE", "value": slot}

    hook = operation_mod.attach_durable_operations(_Root("typing-sample"), runner)
    assert_type(hook, Callable[[], None])
    assert callable(hook)
    hook()

    classify_reply = operation_mod.classify_operation(
        adapter, {"original": reply["value"]["ref"], "descriptor": reply["value"]["descriptor"]},
        {"status": "COMPLETE", "value": {"amount": 7}}, limits)
    assert_type(classify_reply, dict)
    assert classify_reply["kind"] == "accepted"


def test_runner_protocol_shape_is_runtime_checkable() -> None:
    """本地 ``OperationRunner`` Protocol 的形态样例：可调用对象满足、缺失成员不满足。"""
    async def ok_runner(slot: str, input: Any, adapter: Any) -> Any:
        return {"status": "COMPLETE", "value": slot}

    assert isinstance(ok_runner, OperationRunner)

    class NotARunner:
        pass

    assert not isinstance(NotARunner(), OperationRunner)


def test_typing_rejects_missing_required_intent_members_at_runtime() -> None:
    """TypedDict 合同的运行时口径：Intent 值（accepted 的 value）带全部六个键；缺键的
    ``accepted`` 不构成本模块任何返回值（intent 成功值恰好键集合完全一致）。"""
    operation_mod = _operation_module()
    from domain_harness.codec import default_durable_store_limits

    adapter = build_adapter({
        "providerId": "prov-1", "adapterId": "adapter-1", "adapterPin": "pin-1",
        "replay": "never",
        "input": {"id": "op-input-v1", "version": 1, "mode": "identity"},
        "descriptor": {"id": "op-desc-v1", "version": 1, "mode": "identity"},
        "output": {"id": "op-out-v1", "version": 1, "mode": "identity"},
        "resourceNamespace": "ns-1", "resourceKey": "key-1",
        "descriptorValue": {"entity": "ticket", "op": "create"},
        "classify": {"mode": "committed", "receipt": "receipt-1"},
    })
    manifest = DurableRebindManifest.declare(lambda registry: registry.operation(adapter))
    reply = operation_mod.operation_intent(manifest, "run-1", "occ-1", "slot-1",
                                           {"amount": 7}, adapter, default_durable_store_limits())
    value = reply["value"]
    assert set(value) == set(operation_mod.OperationIntent.__required_keys__)
    assert set(value) == {"ref", "input", "descriptor", "descriptorJson",
                          "descriptorDigest", "descriptorCodec"}
