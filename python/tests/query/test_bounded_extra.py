"""B03 ``BoundedQueryElement`` 补充行为测试：源顺序、精确触限、预算快照、回调拒绝与资源清理。"""
from __future__ import annotations

import asyncio
import inspect

import pytest
from dh_oracle.tagged import HOLE

from domain_harness.base import UNDEFINED
from domain_harness.base._sentinel import is_hole, is_undefined

from .query_test_support import expect_query_error


def _select(source, pred, limits):
    from domain_harness.query import BoundedQueryElement

    return BoundedQueryElement().select(source, pred, limits)


def test_source_order_identity_and_complete_has_no_truncation_key() -> None:
    a, b, c, d = {"id": "a"}, {"id": "b"}, {"id": "c"}, {"id": "d"}
    src = [a, b, c, d]
    res = _select(src, lambda item: item["id"] != "b", {"maxVisited": 4, "maxReturned": 4})
    assert res["items"] == [a, c, d]
    assert res["items"][0] is a and res["items"][1] is c and res["items"][2] is d
    assert res["visited"] == 4
    assert res["complete"] is True
    assert res["truncated"] is False
    assert "truncationReason" not in res
    assert src == [a, b, c, d]  # 不修改调用方源列表


def test_exact_limit_and_one_over_matrix() -> None:
    calls: list[int] = []

    def pred_true(x: int) -> bool:
        calls.append(x)
        return True

    res = _select([1, 2, 3, 4, 5], pred_true, {"maxVisited": 5, "maxReturned": 2})
    assert res == {
        "items": [1, 2], "visited": 2, "complete": False, "truncated": True, "truncationReason": "RESULT_LIMIT",
    }
    assert calls == [1, 2]  # 达到结果上限后绝不窥视 index 2 及以后

    calls.clear()
    res = _select([1, 2, 3, 4, 5], pred_true, {"maxVisited": 5, "maxReturned": 5})
    assert res == {"items": [1, 2, 3, 4, 5], "visited": 5, "complete": True, "truncated": False}
    assert calls == [1, 2, 3, 4, 5]

    seen: list[int] = []

    def pred_false(x: int) -> bool:
        seen.append(x)
        return False

    res = _select([1, 2, 3, 4, 5], pred_false, {"maxVisited": 4, "maxReturned": 5})
    assert res == {"items": [], "visited": 4, "complete": False, "truncated": True, "truncationReason": "VISIT_LIMIT"}
    assert seen == [1, 2, 3, 4]

    seen.clear()
    res = _select([1, 2, 3, 4, 5], pred_false, {"maxVisited": 5, "maxReturned": 5})
    assert res["complete"] is True and res["visited"] == 5 and "truncationReason" not in res
    assert seen == [1, 2, 3, 4, 5]

    # 只有最后一个元素命中且恰好填满 maxReturned
    res = _select([10, 20, 30], lambda x: x == 30, {"maxVisited": 3, "maxReturned": 1})
    assert res == {"items": [30], "visited": 3, "complete": True, "truncated": False}


def test_zero_negzero_limits_and_bool_rejection() -> None:
    def never(_x):
        raise AssertionError("must not call predicate")

    assert _select([], never, {"maxVisited": 0, "maxReturned": 0}) == {
        "items": [], "visited": 0, "complete": True, "truncated": False,
    }
    assert _select([1], never, {"maxVisited": 0, "maxReturned": 0})["truncationReason"] == "RESULT_LIMIT"
    assert _select([1], never, {"maxVisited": -0.0, "maxReturned": 5})["truncationReason"] == "VISIT_LIMIT"
    assert _select([1], never, {"maxVisited": 5, "maxReturned": -0.0})["truncationReason"] == "RESULT_LIMIT"

    for bad in (True, False, -1, 1.5, float("nan"), float("inf"), -float("inf"), 2**53, "1", None):
        for field in ("maxVisited", "maxReturned"):
            limits = {"maxVisited": 2, "maxReturned": 2}
            limits[field] = bad
            with expect_query_error("INVALID_INPUT"):
                _select([1, 2], lambda x: True, limits)

    # 整数值浮点预算合法
    assert _select([1, 2], lambda x: True, {"maxVisited": 2.0, "maxReturned": 2.0})["complete"] is True


def test_non_list_source_and_non_function_predicate_rejected() -> None:
    for bad_source in ((1, 2), {1, 2}, {0: 1}, (x for x in [1]), "12", None, 5):
        with expect_query_error("INVALID_INPUT"):
            _select(bad_source, lambda x: True, {"maxVisited": 2, "maxReturned": 2})
    for bad_pred in (None, 123, {}, "pred"):
        with expect_query_error("INVALID_INPUT"):
            _select([1], bad_pred, {"maxVisited": 2, "maxReturned": 2})
    with expect_query_error("INVALID_INPUT"):
        _select([1], lambda x: True, [1, 1])


def test_async_predicate_rejected_before_invocation_even_with_invalid_limits_priority() -> None:
    entered: list[int] = []

    async def pred(x: int) -> bool:
        entered.append(x)
        return True

    with expect_query_error("INVALID_PREDICATE_RESULT"):
        _select([1, 2], pred, {"maxVisited": 2, "maxReturned": 2})
    assert entered == []

    # 限额非法先于 async 函数检查：抛 INVALID_INPUT 而非 INVALID_PREDICATE_RESULT
    with expect_query_error("INVALID_INPUT"):
        _select([1, 2], pred, {"maxVisited": -1, "maxReturned": 1})
    assert entered == []


def test_returned_coroutine_closed_without_running_body_and_no_await() -> None:
    from domain_harness.query import BoundedQueryElement

    ran: list[int] = []

    async def business() -> bool:
        ran.append(1)
        return True

    coro = business()
    with expect_query_error("INVALID_PREDICATE_RESULT"):
        BoundedQueryElement().select([1], lambda _x: coro, {"maxVisited": 1, "maxReturned": 1})
    assert inspect.getcoroutinestate(coro) == inspect.CORO_CLOSED
    assert ran == []


def test_returned_future_exception_observed_without_await() -> None:
    from domain_harness.query import BoundedQueryElement

    loop = asyncio.new_event_loop()
    try:
        fut = loop.create_future()
        fut.set_exception(RuntimeError("rejected promise"))
        with expect_query_error("INVALID_PREDICATE_RESULT"):
            BoundedQueryElement().select([1], lambda _x: fut, {"maxVisited": 1, "maxReturned": 1})
        assert fut.done() and not fut.cancelled()
        assert isinstance(fut.exception(), RuntimeError)
    finally:
        loop.close()


def test_arbitrary_thenable_then_property_never_accessed() -> None:
    from domain_harness.query import BoundedQueryElement

    accesses: list[str] = []

    class Thenable:
        @property
        def then(self):
            accesses.append("then")
            raise AssertionError("then must not be read")

    with expect_query_error("INVALID_PREDICATE_RESULT"):
        BoundedQueryElement().select([1], lambda _x: Thenable(), {"maxVisited": 1, "maxReturned": 1})
    assert accesses == []


class _LimitsWithProps:
    def __init__(self, mv: int, mr: int) -> None:
        self._mv = mv
        self._mr = mr
        self.reads: list[str] = []

    @property
    def maxVisited(self) -> int:
        self.reads.append("maxVisited")
        return self._mv

    @property
    def maxReturned(self) -> int:
        self.reads.append("maxReturned")
        return self._mr


def test_non_dict_limits_object_and_dict_subclass_each_read_once() -> None:
    obj = _LimitsWithProps(2, 5)
    res = _select([1, 2, 3], lambda _x: False, obj)
    assert res == {"items": [], "visited": 2, "complete": False, "truncated": True, "truncationReason": "VISIT_LIMIT"}
    assert sorted(obj.reads) == ["maxReturned", "maxVisited"] and len(obj.reads) == 2

    class CountingDict(dict):
        def __init__(self, **kw):
            super().__init__(kw)
            self.reads: dict[str, int] = {}

        def __getitem__(self, key):
            self.reads[key] = self.reads.get(key, 0) + 1
            return super().__getitem__(key)

    cd = CountingDict(maxVisited=1, maxReturned=1)
    res = _select([10, 20, 30], lambda _x: True, cd)
    assert res["items"] == [10] and res["truncationReason"] == "RESULT_LIMIT"
    assert cd.reads == {"maxVisited": 1, "maxReturned": 1}


def test_limits_getter_exception_propagates_unwrapped() -> None:
    class BadLimits:
        @property
        def maxVisited(self):
            raise RuntimeError("custom getter failure")

        @property
        def maxReturned(self):
            return 1

    from domain_harness.query import BoundedQueryElement

    with pytest.raises(RuntimeError, match="custom getter failure"):
        BoundedQueryElement().select([1], lambda _x: True, BadLimits())


def test_hole_becomes_undefined_sentinel_not_hole_or_none() -> None:
    res = _select([1, HOLE, 3], lambda _x: True, {"maxVisited": 3, "maxReturned": 3})
    assert len(res["items"]) == 3
    assert res["items"][0] == 1 and res["items"][2] == 3
    assert res["items"][1] is UNDEFINED and is_undefined(res["items"][1]) and not is_hole(res["items"][1])
    assert res["items"][1] is not None
    assert res["visited"] == 3 and res["complete"] is True


def test_source_mutation_during_predicate_uses_snapshot_length() -> None:
    src = [1, 2, 3]
    received: list = []

    def pred(item):
        received.append(item)
        if src:
            src.pop()
        return False

    res = _select(src, pred, {"maxVisited": 5, "maxReturned": 5})
    assert res == {"items": [], "visited": 3, "complete": True, "truncated": False}
    assert received[0] == 1 and received[1] == 2 and is_undefined(received[2])


def test_business_exception_and_nonbool_code_and_tv_error_encoding() -> None:
    from domain_harness.query import BoundedQueryElement

    def _biz_fail(_x):
        raise ValueError("biz failure")

    with pytest.raises(ValueError, match="biz failure"):
        BoundedQueryElement().select([1], _biz_fail, {"maxVisited": 1, "maxReturned": 1})

    with expect_query_error("INVALID_PREDICATE_RESULT") as excinfo:
        BoundedQueryElement().select([1], lambda _x: 0, {"maxVisited": 1, "maxReturned": 1})
    from dh_oracle.tagged import encode as oracle_encode

    assert oracle_encode(excinfo.value) == {
        "t": "err", "v": {"name": "TypeError", "message": "DH_STD_QUERY_INVALID_PREDICATE_RESULT", "fields": []},
    }
