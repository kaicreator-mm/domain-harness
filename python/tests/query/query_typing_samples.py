"""B03 typing 正向样例（typing 负例形状由 test_surface / test_typing_samples 的元数据断言覆盖）。

本模块只在测试函数体内被导入（不在测试模块顶层导入），避免收集期绑定父包 ``query`` 属性。
"""
from __future__ import annotations

from typing import Literal, assert_type

from domain_harness.query import (
    BoundedQueryElement,
    BoundedQueryLimits,
    BoundedQueryResult,
    BoundedQueryTruncationReason,
    GraphPath,
    GraphQueryElement,
    GraphQueryLimits,
    GraphQueryOptions,
    GraphQueryResult,
    TypedGraphEdge,
    VectorCandidate,
    VectorMatch,
    VectorQueryElement,
    VectorQueryOptions,
    VectorQueryResult,
)


def check_callable_and_typed_shapes() -> dict[str, object]:
    b_limits: BoundedQueryLimits = {"maxVisited": 4, "maxReturned": 2}
    assert_type(b_limits, BoundedQueryLimits)

    b_element = BoundedQueryElement()
    assert_type(b_element, BoundedQueryElement)

    nums = [1, 2, 3, 4]
    b_res: BoundedQueryResult[int] = b_element.select(nums, lambda x: x % 2 == 0, b_limits)
    assert_type(b_res, BoundedQueryResult[int])
    assert_type(b_res["items"], list[int])
    assert_type(b_res["visited"], int)
    assert_type(b_res["complete"], bool)
    assert_type(b_res["truncated"], bool)

    reason: BoundedQueryTruncationReason = "RESULT_LIMIT"
    assert_type(reason, Literal["VISIT_LIMIT", "RESULT_LIMIT"])
    trunc: BoundedQueryResult[int] = {
        "items": [1], "visited": 1, "complete": False, "truncated": True, "truncationReason": reason,
    }
    assert_type(trunc["truncationReason"], BoundedQueryTruncationReason)

    cand: VectorCandidate[dict[str, int]] = {"id": "v1", "vector": [1.0, 0.0], "item": {"score": 1}}
    assert_type(cand, VectorCandidate[dict[str, int]])
    assert_type(cand["id"], str)
    assert_type(cand["vector"], list[float])

    v_options: VectorQueryOptions = {"topK": 1, "maxVisited": 1, "dimension": 2, "metric": "COSINE"}
    assert_type(v_options, VectorQueryOptions)
    assert_type(v_options["metric"], Literal["COSINE", "L2"])
    assert_type(v_options["topK"], int)
    assert_type(v_options["maxVisited"], int)
    assert_type(v_options["dimension"], int)

    v_element = VectorQueryElement()
    assert_type(v_element, VectorQueryElement)
    v_res: VectorQueryResult[dict[str, int]] = v_element.search(
        [cand], [1.0, 0.0], lambda item: item["score"] == 1, v_options,
    )
    assert_type(v_res, VectorQueryResult[dict[str, int]])
    assert_type(v_res["matches"], list[VectorMatch[dict[str, int]]])

    match: VectorMatch[str] = {"id": "m", "item": "payload", "distance": 0.5}
    assert_type(match, VectorMatch[str])
    assert_type(match["distance"], float)
    assert_type(match["item"], str)

    edge: TypedGraphEdge = {"from": "A", "to": "B", "type": "REL"}
    assert_type(edge, TypedGraphEdge)
    assert_type(edge["from"], str)
    assert_type(edge["to"], str)
    assert_type(edge["type"], str)

    g_limits: GraphQueryLimits = {"maxDepth": 2, "maxVisited": 10, "maxReturned": 3}
    assert_type(g_limits, GraphQueryLimits)
    g_options: GraphQueryOptions = {
        "start": "A", "target": "B", "direction": "OUT", "relationTypes": ["REL"], "limits": g_limits,
    }
    assert_type(g_options, GraphQueryOptions)
    assert_type(g_options["direction"], Literal["OUT", "IN", "BOTH"])
    assert_type(g_options["limits"], GraphQueryLimits)
    assert_type(g_options["start"], str)
    assert_type(g_limits["maxDepth"], int)

    g_element = GraphQueryElement()
    assert_type(g_element, GraphQueryElement)
    g_res: GraphQueryResult = g_element.search([edge], g_options)
    assert_type(g_res, GraphQueryResult)
    assert_type(g_res["paths"], list[GraphPath])

    path: GraphPath = {"nodes": ["A", "B"], "edgeTypes": ["REL"]}
    assert_type(path, GraphPath)
    assert_type(path["nodes"], list[str])
    assert_type(path["edgeTypes"], list[str])

    return {
        "b_res": b_res,
        "trunc": trunc,
        "v_res": v_res,
        "g_res": g_res,
        "reason": reason,
    }
