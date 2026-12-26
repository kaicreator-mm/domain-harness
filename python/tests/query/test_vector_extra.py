"""B03 ``VectorQueryElement`` 补充行为测试：位串精度、排序 tie-break、惰性属性读取与作用域边界。"""
from __future__ import annotations

import inspect
import math
import struct

from dh_oracle.tagged import JsBigInt

from .query_test_support import expect_query_error


def _search(source, query, scope, options):
    from domain_harness.query import VectorQueryElement

    return VectorQueryElement().search(source, query, scope, options)


def _hex(value: float) -> str:
    return struct.pack(">d", value).hex()


def test_hypot2_v8_special_cases_and_positive_zero() -> None:
    from domain_harness.query._vector import _hypot2

    assert _hypot2(math.inf, math.nan) == math.inf
    assert _hypot2(math.nan, math.inf) == math.inf
    assert math.isnan(_hypot2(math.nan, 0.0))
    zero = _hypot2(0.0, -0.0)
    assert zero == 0.0 and math.copysign(1.0, zero) == 1.0
    assert _hypot2(5.0, 0.0) == 5.0
    assert _hypot2(1.0, 1.0) == math.sqrt(2.0)
    tiny = _hypot2(3e-300, 4e-300)
    assert tiny > 0.0 and abs(tiny / 5e-300 - 1.0) < 1e-15


def test_exact_axis_distances_bits_and_cosine_clamp() -> None:
    res = _search(
        [{"id": "c4", "vector": [0, 4], "item": "q"}, {"id": "a3", "vector": [3, 0], "item": "p"},
         {"id": "b7", "vector": [7, 0], "item": "r"}],
        [0, 0], lambda _item: True,
        {"metric": "L2", "dimension": 2, "topK": 3, "maxVisited": 3},
    )
    assert [(m["id"], m["item"]) for m in res["matches"]] == [("a3", "p"), ("c4", "q"), ("b7", "r")]
    assert [_hex(m["distance"]) for m in res["matches"]] == [
        "4008000000000000",  # 3.0
        "4010000000000000",  # 4.0
        "401c000000000000",  # 7.0
    ]
    assert res["complete"] is True and "truncationReason" not in res

    cos_res = _search(
        [{"id": "opp", "vector": [-1, 0], "item": 3}, {"id": "orth", "vector": [0, 1], "item": 2},
         {"id": "same", "vector": [1, 0], "item": 1}],
        [1, 0], lambda _item: True,
        {"metric": "COSINE", "dimension": 2, "topK": 3, "maxVisited": 3},
    )
    assert [m["id"] for m in cos_res["matches"]] == ["same", "orth", "opp"]
    assert [_hex(m["distance"]) for m in cos_res["matches"]] == [
        "0000000000000000",  # 0.0
        "3ff0000000000000",  # 1.0
        "4000000000000000",  # 2.0
    ]


def test_sort_tiebreak_utf16_order_source_index_and_topk_not_truncation() -> None:
    # 距离全为 0（L2 query=[5] 与候选 vector=[5] 相同）：按 distance -> UTF-16 id -> sourceIndex 排序。
    # UTF-16 码元序：'a'(0x61) < 'z'(0x7A) < U+10000(首码元 0xD800) < U+E000(0xE000)。
    src = [
        {"id": "z", "vector": [5], "item": "z"},
        {"id": "\ue000", "vector": [5], "item": "e000"},
        {"id": "\U00010000", "vector": [5], "item": "10000"},
        {"id": "a", "vector": [5], "item": "a"},
    ]
    res = _search(src, [5], lambda _i: True, {"metric": "L2", "dimension": 1, "topK": 4, "maxVisited": 4})
    assert [m["id"] for m in res["matches"]] == ["a", "z", "\U00010000", "\ue000"]
    assert [m["item"] for m in res["matches"]] == ["a", "z", "10000", "e000"]

    # 同 id 同距离按 sourceIndex 次序保留原先后者被 topK 弹出；访问完 complete=True 且无截断原因。
    dup = [{"id": "dup", "vector": [1], "item": name} for name in ("first", "second", "third")]
    res = _search(dup, [1], lambda _i: True, {"metric": "L2", "dimension": 1, "topK": 2, "maxVisited": 3})
    assert [m["item"] for m in res["matches"]] == ["first", "second"]
    assert res["complete"] is True and res["truncated"] is False and "truncationReason" not in res
    assert res["visited"] == 3


class _ProbeCandidate:
    def __init__(self, cid, item, vector) -> None:
        self._cid = cid
        self._item = item
        self._vector = vector
        self.reads: list[str] = []

    @property
    def id(self):
        self.reads.append("id")
        return self._cid

    @property
    def item(self):
        self.reads.append("item")
        return self._item

    @property
    def vector(self):
        self.reads.append("vector")
        return self._vector


def test_excluded_candidate_never_reads_id_or_vector_and_admitted_reads_once() -> None:
    excluded = _ProbeCandidate("", 0, "not-even-a-list")
    included = _ProbeCandidate("ok", 1, [2])
    res = _search([excluded, included], [2], lambda item: item == 1, {"metric": "L2", "dimension": 1, "topK": 5, "maxVisited": 2})
    assert excluded.reads == ["item"]
    assert included.reads == ["item", "id", "vector"]
    assert [(m["id"], m["item"]) for m in res["matches"]] == [("ok", 1)]


def test_source_mutation_detected_after_scope_false_and_inside_id_getter() -> None:
    src = [{"id": "1", "vector": [1], "item": 1}, {"id": "2", "vector": [2], "item": 2}]

    def pop_and_exclude(_item):
        src.pop()
        return False

    with expect_query_error("VECTOR_SOURCE_CHANGED"):
        _search(src, [1], pop_and_exclude, {"metric": "L2", "dimension": 1, "topK": 2, "maxVisited": 2})

    src2 = [{"id": "1", "vector": [1], "item": 1}, {"id": "2", "vector": [2], "item": 2}]

    class MutatingIdCandidate:
        item = 1
        vector = [1]

        @property
        def id(self):
            src2.pop()
            return "1"

    src2 = [MutatingIdCandidate(), src2[1]]

    with expect_query_error("VECTOR_SOURCE_CHANGED"):
        _search(src2, [1], lambda _i: True, {"metric": "L2", "dimension": 1, "topK": 2, "maxVisited": 2})


def test_scope_rejection_codes_and_coroutine_cleanup() -> None:
    opts = {"metric": "L2", "dimension": 1, "topK": 1, "maxVisited": 1}
    cand = [{"id": "x", "vector": [1], "item": 1}]

    entered: list[int] = []

    async def async_scope(_item):
        entered.append(1)
        return True

    with expect_query_error("VECTOR_INPUT"):
        _search(cand, [1], async_scope, opts)
    assert entered == []

    for bad in (None, 1, 0, "true", []):
        with expect_query_error("SCOPE_RESULT"):
            _search(cand, [1], lambda _i, b=bad: b, opts)

    async def coro_body() -> bool:
        return True

    coro = coro_body()
    with expect_query_error("SCOPE_RESULT"):
        _search(cand, [1], lambda _i: coro, opts)
    assert inspect.getcoroutinestate(coro) == inspect.CORO_CLOSED

    # scope 非 boolean 优先于 source 变更检测
    src3 = [{"id": "x", "vector": [1], "item": 1}, {"id": "y", "vector": [2], "item": 2}]

    def pop_and_return_number(_i):
        src3.pop()
        return 1

    with expect_query_error("SCOPE_RESULT"):
        _search(src3, [1], pop_and_return_number, opts)


def test_input_budget_metric_and_component_validation_codes() -> None:
    cand = [{"id": "x", "vector": [1], "item": 1}]
    base = {"metric": "L2", "dimension": 1, "topK": 1, "maxVisited": 1}

    for bad in (True, False, -1, 1.5, float("nan"), float("inf"), 2**53, "1", None):
        for field in ("topK", "maxVisited"):
            opts = dict(base)
            opts[field] = bad
            with expect_query_error("VECTOR_INPUT"):
                _search(cand, [1], lambda _i: True, opts)
    for bad_dim in (True, 0, -1, 1.5, float("nan"), float("inf"), 2**53, None):
        opts = dict(base, dimension=bad_dim)
        with expect_query_error("VECTOR_INPUT"):
            _search(cand, [1], lambda _i: True, opts)
    for bad_metric in ("cosine", "l2", "L1", "", None, 1):
        opts = dict(base, metric=bad_metric)
        with expect_query_error("VECTOR_INPUT"):
            _search(cand, [1], lambda _i: True, opts)

    # 分量类型：bool / JsBigInt / 超出 float64 的巨型 int / NaN / Inf 均为 VECTOR_VALUE（非 VECTOR_INPUT）
    for bad_v in (True, False, JsBigInt(1), 10**400, float("nan"), float("inf"), -float("inf"), None):
        with expect_query_error("VECTOR_VALUE"):
            _search(cand, [bad_v], lambda _i: True, base)
        with expect_query_error("VECTOR_VALUE"):
            _search([{"id": "x", "vector": [bad_v], "item": 1}], [1], lambda _i: True, base)

    # 零范数：仅 COSINE 拒绝，查询与候选均适用
    with expect_query_error("VECTOR_ZERO_NORM"):
        _search(cand, [0], lambda _i: True, dict(base, metric="COSINE"))
    with expect_query_error("VECTOR_ZERO_NORM"):
        _search([{"id": "z", "vector": [-0.0], "item": 1}], [1], lambda _i: True, dict(base, metric="COSINE"))

    # id 只在 scope 通过之后检查；空字符串/null/非字符串抛 VECTOR_ID
    for bad_id in ("", None, 1, True):
        with expect_query_error("VECTOR_ID"):
            _search([{"id": bad_id, "vector": [1], "item": 1}], [1], lambda _i: True, base)
    res = _search([{"id": None, "vector": [1], "item": 0}], [1], lambda _i: False, base)
    assert res == {"matches": [], "visited": 1, "complete": True, "truncated": False}


def test_topk_zero_maxvisited_zero_and_empty_source_ordering() -> None:
    cand = [{"id": "x", "vector": [1], "item": 1}]
    l2 = {"metric": "L2", "dimension": 1, "topK": 0, "maxVisited": 0}

    res = _search(cand, [1], lambda _i: (_ for _ in ()).throw(AssertionError("no scope")), l2)
    assert res == {"matches": [], "visited": 0, "complete": False, "truncated": True, "truncationReason": "RESULT_LIMIT"}

    res = _search([], [1], lambda _i: True, l2)
    assert res == {"matches": [], "visited": 0, "complete": True, "truncated": False}

    # maxVisited=0 且 topK>0 非空源：VISIT_LIMIT 且 visited=0
    res = _search(cand, [1], lambda _i: True, dict(l2, topK=1))
    assert res == {"matches": [], "visited": 0, "complete": False, "truncated": True, "truncationReason": "VISIT_LIMIT"}


def test_vector_options_dict_subclass_read_once() -> None:
    class CountingOptions(dict):
        def __init__(self, **kw):
            super().__init__(kw)
            self.reads: dict[str, int] = {}

        def __getitem__(self, key):
            self.reads[key] = self.reads.get(key, 0) + 1
            return super().__getitem__(key)

    opts = CountingOptions(topK=1, maxVisited=3, dimension=1, metric="L2")
    src = [{"id": "a", "vector": [1], "item": 1}, {"id": "b", "vector": [2], "item": 2}]
    res = _search(src, [1], lambda _i: True, opts)
    assert opts.reads == {"topK": 1, "maxVisited": 1, "dimension": 1, "metric": 1}
    assert res["matches"][0]["id"] == "a"
