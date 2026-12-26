"""I01 Python 侧语义单元测试：参照覆盖不到的内部接缝、新鲜度/别名、可选键缺失与无警告约定。

与 ``test_reference.py`` 互补：参照钉 TS 可观察行为；这里钉 Python 侧的内部合同
（helper 边界、返回对象全新分配、``value`` 按引用保留、可选键缺失不带键、协程替身无警告）。
"""
from __future__ import annotations

import json
from typing import Any

import pytest
from dh_oracle.tagged import HOLE

from domain_harness.base import UNDEFINED, Undefined
from domain_harness.decision import (
    InteractionCandidate,
    InteractionField,
    dependency_order,
    dense,
    invalidate_evidence,
    opaque_id,
    prepare_candidates,
    resolve_evidence,
    select_next_decision,
    valid_limit,
)
from domain_harness.decision._evidence import EvidenceValidity
from domain_harness.decision._js import js_nonempty, js_trim, strict_eq


# ---------------------------------------------------------------- _semantic 接缝

@pytest.mark.parametrize("value,expected", [
    ("a", True),
    ("Z9._-:", True),
    ("a" * 128, True),
    ("a" * 129, False),
    ("", False),
    (".lead", False),
    ("-trail", False),
    ("constructor", False),
    ("prototype", False),
    ("a\n", True),          # JS $ 锚允许串尾换行前匹配
    ("a b", False),
    ("büro", False),
    ("héllo", False),
    (7, False),
    (None, False),
    (True, False),
    (UNDEFINED, False),
    (["a"], False),
])
def test_opaque_id_matches_ts_regex(value: Any, expected: bool) -> None:
    assert opaque_id(value) is expected


@pytest.mark.parametrize("n,maximum,expected", [
    (0, 4096, True), (4096, 4096, True), (4097, 4096, False), (-1, 4096, False),
    (1.5, 4096, False), (2**53 - 1, 4096, False), (2**53, 4096, False),
    (True, 4096, False), (False, 4096, False), (None, 4096, False), ("1", 4096, False),
    (256, 256, True), (257, 256, False),
])
def test_valid_limit_matches_ts_valid_limit(n: Any, maximum: int, expected: bool) -> None:
    assert valid_limit(n, maximum) is expected


def test_dense_treats_oracle_hole_sentinels_as_sparse() -> None:
    assert dense([1, 2, 3]) is True
    assert dense([]) is True
    assert dense(["a", HOLE]) is False
    assert dense([HOLE, HOLE]) is False


def test_dependency_order_kahn_starts_from_zero_indegree_in_keys_order() -> None:
    keys = ["c", "a", "b", "d"]
    children = {"a": ["b"], "b": ["d"], "c": ["a"], "d": []}
    indegree = {"c": 0, "a": 1, "b": 1, "d": 1}
    assert dependency_order(keys, children, indegree) == ["c", "a", "b", "d"]


def test_dependency_order_reports_cycles_as_none() -> None:
    assert dependency_order(["a", "b"], {"a": ["b"], "b": ["a"]}, {"a": 1, "b": 1}) is None
    assert dependency_order(["a"], {"a": ["a"]}, {"a": 1}) is None


def test_dependency_order_partial_start_still_orders_transitively() -> None:
    keys = ["x", "p", "q"]
    children = {"p": ["x"], "q": [], "x": []}
    indegree = {"x": 1, "p": 0, "q": 0}
    assert dependency_order(keys, children, indegree) == ["p", "q", "x"]


# ---------------------------------------------------------------- JS 标量语义

@pytest.mark.parametrize("text,expected", [
    ("  x  ", "x"),
    ("\ufeffx", "x"),      # ZWNBSP 属于 JS trim 集合
    ("x\u00a0", "x"),
    ("x\x1c", "x\x1c"),    # \x1c 是 Python strip 的空白但不是 JS 的
    ("x\x85", "x\x85"),    # NEL 同上
])
def test_js_trim_uses_ecmascript_charset(text: str, expected: str) -> None:
    assert js_trim(text) == expected
    assert js_nonempty("  ") is False
    assert js_nonempty(5) is False


def test_strict_eq_separates_bools_numbers_and_nullish() -> None:
    assert strict_eq(1, True) is False
    assert strict_eq(0, False) is False
    assert strict_eq(1, 1.0) is True
    assert strict_eq(None, UNDEFINED) is False
    assert strict_eq(UNDEFINED, UNDEFINED) is True
    assert strict_eq(None, None) is True
    assert strict_eq("a", "a") is True
    assert strict_eq(float("nan"), float("nan")) is False


# ---------------------------------------------------------------- 返回对象新鲜度与可选键缺失

def _resolved(requirements: Any, observations: Any, context: Any, policy: Any, max_items: int) -> Any:
    return resolve_evidence(requirements, observations, context, policy, max_items)


def test_failure_objects_are_fresh_dicts_without_extra_keys() -> None:
    first = _resolved([{"key": "x", "accepts": ["authority"]}], [], {"scope": "s", "revisions": {}}, {"equal": lambda *_: True}, 0)
    second = _resolved([{"key": "x", "accepts": ["authority"]}], [], {"scope": "s", "revisions": {}}, {"equal": lambda *_: True}, 0)
    assert first == {"complete": False, "reason": "LIMIT"}
    assert first is not second
    assert "items" not in first
    assert set(first) == {"complete", "reason"}
    for key in ("stale", "retained", "status", "value", "key"):
        assert key not in first


def test_success_objects_omit_optional_keys() -> None:
    result = select_next_decision(
        [{"key": "a", "dependsOn": [], "applicable": "yes", "required": "yes", "satisfied": "yes", "priority": 1}],
        {"maxItems": 8, "maxDependencies": 8},
    )
    assert result["status"] == "ready"
    assert "key" not in result and "reason" not in result
    row_item = result["rows"][0]
    assert row_item == {"key": "a", "disposition": "satisfied", "reason": "SATISFIED", "blockedBy": []}

    next_result = select_next_decision(
        [{"key": "a", "dependsOn": [], "applicable": "yes", "required": "yes", "satisfied": "no", "priority": 1}],
        {"maxItems": 8, "maxDependencies": 8},
    )
    assert next_result["status"] == "next" and next_result["key"] == "a"
    assert "reason" not in next_result


def test_resolved_item_value_keeps_identity_by_reference() -> None:
    value = {"revision": "r1", "nested": [1, 2]}
    result = _resolved(
        [{"key": "x", "accepts": ["authority"]}],
        [{"key": "x", "origin": "authority", "state": "known", "value": value,
          "source": {"id": "owner", "scope": "s", "revision": "r1"}}],
        {"scope": "s", "revisions": {"owner": "r1"}},
        {"equal": lambda *_: True},
        8,
    )
    item = result["items"][0]
    assert item["value"] is value
    assert item["evidence"][0]["value"] is value
    # 元数据是全新副本：修改输入 source 不影响已返回的快照。
    assert item["evidence"][0]["source"] == {"id": "owner", "scope": "s", "revision": "r1"}


def test_snapshot_drops_extra_source_fields_but_keeps_value_object() -> None:
    value = object()
    private = {"token": "PRIVATE"}
    result = _resolved(
        [{"key": "x", "accepts": ["authority"]}],
        [{"key": "x", "origin": "authority", "state": "known", "value": value, "private": private,
          "source": {"id": "owner", "scope": "s", "revision": "r1", "validity": {"from": 0, "until": 5}, "token": "PRIVATE"}}],
        {"scope": "s", "revisions": {"owner": "r1"}, "asOf": 3},
        {"equal": lambda *_: True},
        8,
    )
    evidence = result["items"][0]["evidence"][0]
    assert set(evidence) == {"key", "origin", "source", "state", "value"}
    assert set(evidence["source"]) == {"id", "scope", "revision", "validity"}
    assert set(evidence["source"]["validity"]) == {"from", "until"}
    assert evidence["value"] is value


def test_invalidations_output_follows_keys_order_and_is_fresh() -> None:
    keys = ["a", "b", "c"]
    first = invalidate_evidence(keys, ["a"], [{"key": "c", "dependsOn": ["b"]}, {"key": "b", "dependsOn": ["a"]}],
                                {"maxItems": 8, "maxDependencies": 8})
    second = invalidate_evidence(keys, ["a"], [{"key": "c", "dependsOn": ["b"]}, {"key": "b", "dependsOn": ["a"]}],
                                 {"maxItems": 8, "maxDependencies": 8})
    assert first == {"complete": True, "stale": ["a", "b", "c"], "retained": []}
    assert first is not second and first["stale"] is not second["stale"]


def test_prepare_candidates_keeps_business_values_by_reference_and_orders_stably() -> None:
    shared = {"payload": [1]}
    entries = [
        {"id": "first", "scope": "s", "revision": "r", "value": shared},
        {"id": "second", "scope": "s", "revision": "r", "value": 1},
        {"id": "third", "scope": "s", "revision": "r", "value": 1},
    ]
    result = prepare_candidates(
        {"scope": "s", "revision": "r", "status": "complete", "entries": entries},
        {"scope": "s", "revision": "r"},
        {
            "assess": lambda _entry: {"status": "eligible"},
            "project": lambda entry: {"label": entry["id"], "priority": 0, "cells": ["c"], "reason": "R"},
            "comparisonLabels": ["L"],
        },
        {"maxVisited": 8, "maxReturned": 8},
    )
    assert result["status"] == "available" and result["complete"] is True
    # 同优先级保持访问顺序（稳定排序）。
    assert [entry["id"] for entry in result["entries"]] == ["first", "second", "third"]
    assert result["entries"][0]["value"] is shared
    assert result["issues"] == [] and result["incompleteReasons"] == []
    assert result["comparison"] == [{"label": "L", "cells": {"first": "c", "second": "c", "third": "c"}}]
    # options 只带显示投影，绝不携带业务 value。
    assert all("value" not in option for option in result["options"])
    assert all(set(option) == {"id", "label", "reason"} for option in result["options"])
    json.dumps(result, default=lambda _o: None)  # 结果可整体 JSON 序列化（无 UNDEFINED 哨兵残留）


def test_candidate_value_may_be_none_but_not_missing() -> None:
    result = prepare_candidates(
        {"scope": "s", "revision": "r", "status": "complete",
         "entries": [{"id": "one", "scope": "s", "revision": "r", "value": None}]},
        {"scope": "s", "revision": "r"},
        {
            "assess": lambda _entry: {"status": "eligible"},
            "project": lambda entry: {"label": entry["id"], "priority": 1, "cells": [""]},
            "comparisonLabels": ["L"],
        },
        {"maxVisited": 8, "maxReturned": 8},
    )
    assert result["status"] == "available"
    assert result["entries"][0]["value"] is None


def test_assessment_may_return_arbitrary_plain_object_with_extra_keys() -> None:
    """TS record() 只要求普通对象；多余键被忽略（与 source 的额外凭据字段一样不参与投影）。"""
    result = prepare_candidates(
        {"scope": "s", "revision": "r", "status": "complete",
         "entries": [{"id": "one", "scope": "s", "revision": "r", "value": 1}]},
        {"scope": "s", "revision": "r"},
        {
            "assess": lambda _entry: {"status": "eligible", "extra": "ignored", "reason": None},
            "project": lambda entry: {"label": entry["id"], "priority": 1, "cells": ["x"], "unknownField": 7},
            "comparisonLabels": ["L"],
        },
        {"maxVisited": 8, "maxReturned": 8},
    )
    assert result["status"] == "available"
    assert set(result["options"][0]) == {"id", "label"}  # 未定义的 reason/scope/recommended 不带键


# ---------------------------------------------------------------- 无警告约定（recwarn）

def test_disposed_rank_coroutine_emits_no_warnings(recwarn: Any) -> None:
    async def _rank_value() -> int:
        return 1  # pragma: no cover - 协程体不执行

    def rank(_item: Any) -> Any:
        return _rank_value()  # 同步函数返回真实协程：被 synchronous() 丢弃并判 POLICY_FAILED

    result = _resolved(
        [{"key": "x", "accepts": ["authority"]}],
        [{"key": "x", "origin": "authority", "state": "known", "value": 1,
          "source": {"id": "owner", "scope": "s", "revision": "r"}}],
        {"scope": "s", "revisions": {"owner": "r"}},
        {"equal": lambda *_: True, "rank": rank},
        8,
    )
    assert result == {"complete": False, "reason": "POLICY_FAILED"}
    assert recwarn.list == []


def test_disposed_assess_coroutine_emits_no_warnings(recwarn: Any) -> None:
    async def assess(_entry: Any) -> dict[str, str]:
        return {"status": "eligible"}  # pragma: no cover - 协程体不执行

    result = prepare_candidates(
        {"scope": "s", "revision": "r", "status": "complete",
         "entries": [{"id": "one", "scope": "s", "revision": "r", "value": 1}]},
        {"scope": "s", "revision": "r"},
        {
            "assess": assess,
            "project": lambda entry: {"label": entry["id"], "priority": 1, "cells": ["x"]},
            "comparisonLabels": ["L"],
        },
        {"maxVisited": 8, "maxReturned": 8},
    )
    assert result == {"status": "failed", "complete": False, "reason": "ASSESSMENT_FAILED"}
    assert recwarn.list == []


# ---------------------------------------------------------------- 类型样例（typing 负例用运行时断言）

def test_typeddict_runtime_contracts() -> None:
    import typing

    assert typing.is_typeddict(InteractionCandidate)
    assert typing.is_typeddict(InteractionField)
    assert typing.is_typeddict(EvidenceValidity)
    assert InteractionCandidate.__required_keys__ == frozenset({"id", "label"})
    assert InteractionCandidate.__optional_keys__ == frozenset({"reason", "scope", "recommended"})
    assert InteractionField.__required_keys__ == frozenset({"id", "label", "kind"})
    assert EvidenceValidity.__required_keys__ == frozenset({"from", "until"})
    assert EvidenceValidity.__optional_keys__ == frozenset()


def test_structural_misuse_raises_like_ts_undefined_reads() -> None:
    """结构性误用（读 undefined 属性）按 V8 文案抛 TypeError，与参照 throw 场景一致。"""
    with pytest.raises(TypeError) as excinfo:
        _resolved(
            [{"key": "x", "accepts": ["authority"]}],
            [{"key": "x", "origin": "authority", "state": "known", "value": 1}],
            {"scope": "s", "revisions": {"owner": "r"}},
            {"equal": lambda *_: True},
            8,
        )
    assert str(excinfo.value) == "Cannot read properties of undefined (reading 'validity')"


def test_undefined_sentinel_is_not_a_valid_known_value() -> None:
    result = _resolved(
        [{"key": "x", "accepts": ["authority"]}],
        [{"key": "x", "origin": "authority", "state": "known", "value": UNDEFINED,
          "source": {"id": "owner", "scope": "s", "revision": "r"}}],
        {"scope": "s", "revisions": {"owner": "r"}},
        {"equal": lambda *_: True},
        8,
    )
    assert result == {"complete": False, "reason": "INVALID_EVIDENCE"}


def test_undefined_class_is_distinct_from_none() -> None:
    assert isinstance(UNDEFINED, Undefined)
    assert UNDEFINED is not None
    assert bool(UNDEFINED) is False
