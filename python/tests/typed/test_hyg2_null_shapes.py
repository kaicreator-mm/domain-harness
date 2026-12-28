"""HYG2（CTRL-OBS-10）typed 字段级语义测试——参照工具之外的直构断言。

``scoreSemantics`` 的宿主入口形态已由参照记录锁定
（``typed-decision-id/adapter-score-semantics-null-invalid``，含键缺失对照）；此处补
公共方法直测：缺失/undefined → UNDEFINED 哨兵（未声明），显式 null 原样透传给构造期
校验拒绝（standard-typed-decision.ts:58，Node v22.23.3 实测 T1）。
"""
from __future__ import annotations

from typing import Any

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.typed._element import TypedDecisionElement, _declared_semantics


class _Adapter:
    id = "adapter-1"
    revision = "r7"
    limits = {"requestBytes": 16, "responseBytes": 16, "timeoutMs": 1000}

    def infer(self, projection: Any, signal: Any) -> Any:
        return {"status": "COMPLETE", "value": {"kind": "abstain"}}


def test_declared_semantics_absent_is_undefined_sentinel() -> None:
    # 键缺失对照组：TS `adapter.scoreSemantics === undefined`（:58/:60）→ 未声明。
    assert _declared_semantics(_Adapter()) is UNDEFINED


def test_declared_semantics_explicit_null_passes_through_raw() -> None:
    # HYG2：None（JSON null）不再与缺失合并，原样返回交由构造期 `!== undefined` 分支拒绝。
    adapter = _Adapter()
    adapter.scoreSemantics = None
    assert _declared_semantics(adapter) is None


def test_constructor_rejects_null_semantics_accepts_undefined_and_missing() -> None:
    # TS（Node 实测 T1/T2/T3）：null → Error('TYPED_DECISION_ADAPTER_INVALID')；
    # undefined/缺失 → 合法构造。
    null_adapter = _Adapter()
    null_adapter.scoreSemantics = None
    with pytest.raises(Exception) as excinfo:
        TypedDecisionElement(null_adapter)
    assert type(excinfo.value).__name__ == "TypedDecisionAdapterInvalidError"

    undefined_adapter = _Adapter()
    undefined_adapter.scoreSemantics = UNDEFINED
    assert TypedDecisionElement(undefined_adapter)._adapter.scoreSemantics is UNDEFINED

    element = TypedDecisionElement(_Adapter())
    assert element._adapter.scoreSemantics is UNDEFINED


def test_constructor_malformed_adapter_attribute_reads_match_ts() -> None:
    """RV3-M02-OBS-1：构造期畸形适配器的属性读取按 TS 逐形态对齐（Node v22.23.3 实测）。

    TS `!id(adapter.id)||!id(adapter.revision)||typeof adapter.infer!=='function'`（:57-58）
    先短路：缺 `id` / `revision` / `infer` 属性读出 undefined → 同一合同错误
    `TYPED_DECISION_ADAPTER_INVALID`（`new TypedDecisionElement({})` 亦然）；id/revision/
    infer 合法而 `limits` 缺失 / null 时 `limits.requestBytes` 抛裸 TypeError（V8 同文案
    `Cannot read properties of undefined/null (reading 'requestBytes')`）；`limits` 缺键
    → `positive(undefined)` 假 → 同一合同错误。属性存在且为 None 仍是 None（`_is_id(None)`
    假 → 合同错误）。旧 Python 实现在缺属性处抛原生 `AttributeError`。
    """
    infer = lambda projection, signal: {"kind": "abstain"}  # noqa: E731
    limits = {"requestBytes": 16, "responseBytes": 16, "timeoutMs": 1000}

    # 缺 id / revision / infer 属性（以及空对象）→ 合同错误，不是原生 AttributeError
    for name, adapter in (
        ("empty-object", type("A", (), {})()),
        ("missing-id", type("A", (), {"revision": "r7", "limits": limits, "infer": infer})()),
        ("missing-revision", type("A", (), {"id": "adapter-1", "limits": limits, "infer": infer})()),
        ("missing-infer", type("A", (), {"id": "adapter-1", "revision": "r7", "limits": limits})()),
    ):
        with pytest.raises(Exception) as excinfo:
            TypedDecisionElement(adapter)
        assert type(excinfo.value).__name__ == "TypedDecisionAdapterInvalidError", name

    # 属性存在且为 None（JSON null）→ 同一合同错误（`id(null)` 假）
    for name in ("id", "revision"):
        adapter = _Adapter()
        setattr(adapter, name, None)
        with pytest.raises(Exception) as excinfo:
            TypedDecisionElement(adapter)
        assert type(excinfo.value).__name__ == "TypedDecisionAdapterInvalidError", name

    # id/revision/infer 合法而 limits 缺失 / null → 裸 TypeError（V8 同文案）
    missing = type("A", (), {"id": "adapter-1", "revision": "r7", "infer": infer})()
    with pytest.raises(TypeError) as excinfo:
        TypedDecisionElement(missing)
    assert str(excinfo.value) == "Cannot read properties of undefined (reading 'requestBytes')"

    nulled = type("A", (), {"id": "adapter-1", "revision": "r7", "limits": None, "infer": infer})()
    with pytest.raises(TypeError) as excinfo:
        TypedDecisionElement(nulled)
    assert str(excinfo.value) == "Cannot read properties of null (reading 'requestBytes')"

    # limits 缺键 → 合同错误（positive(undefined) 假）
    partial = type("A", (), {"id": "adapter-1", "revision": "r7", "limits": {"requestBytes": 16}, "infer": infer})()
    with pytest.raises(Exception) as excinfo:
        TypedDecisionElement(partial)
    assert type(excinfo.value).__name__ == "TypedDecisionAdapterInvalidError"

    # 合法构造不受影响
    assert TypedDecisionElement(_Adapter())._adapter.limits.timeoutMs == 1000


@pytest.mark.parametrize("limits", [
    "x", 5, True, [], [1], (1, 2), (lambda: 0), object(),
], ids=["string", "number", "bool", "empty-array", "array", "tuple", "function", "plain-object"])
def test_constructor_non_dict_limits_fail_contract_not_attribute_error(limits: Any) -> None:
    """HYG4 B（RV-HYG3b-1）：``limits`` 为非 dict 时 TS 的 ``limits.requestBytes``
    （standard-typed-decision.ts:57）是 JS 属性读取——字符串 / 数字 / 布尔 / 数组 /
    函数 / 任意无该属性的对象读出 undefined → ``positive(undefined)`` 假 →
    ``TYPED_DECISION_ADAPTER_INVALID``（Node v22.23.3 逐形态实测）。旧实现
    ``limits.get(name)`` 抛裸 ``AttributeError``（缺陷）。对照组：dict 缺键 /
    显式 None 值同样合同错误（既有行为不变）。"""
    infer = lambda projection, signal: {"kind": "abstain"}  # noqa: E731
    adapter = type("A", (), {"id": "adapter-1", "revision": "r7", "infer": infer, "limits": limits})()
    with pytest.raises(Exception) as excinfo:
        TypedDecisionElement(adapter)
    assert type(excinfo.value).__name__ == "TypedDecisionAdapterInvalidError"
    assert str(excinfo.value) == "TYPED_DECISION_ADAPTER_INVALID"

    # 对照组（dict 形态，非 dict 修复不改变）：缺键 / None 值 → 同一合同错误。
    partial = type("A", (), {"id": "adapter-1", "revision": "r7", "infer": infer,
                             "limits": {"requestBytes": 16, "timeoutMs": 1000}})()
    with pytest.raises(Exception) as excinfo:
        TypedDecisionElement(partial)
    assert type(excinfo.value).__name__ == "TypedDecisionAdapterInvalidError"
    nulled = type("A", (), {"id": "adapter-1", "revision": "r7", "infer": infer,
                            "limits": {"requestBytes": None, "responseBytes": 16,
                                       "timeoutMs": 1000}})()
    with pytest.raises(Exception) as excinfo:
        TypedDecisionElement(nulled)
    assert type(excinfo.value).__name__ == "TypedDecisionAdapterInvalidError"
