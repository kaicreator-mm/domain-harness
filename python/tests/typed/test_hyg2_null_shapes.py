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
