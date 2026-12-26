"""DomainHarness Python 有限检索模块（B03，移植 ``standard-query.ts`` 与 ``standard-vector-graph.ts``）。

导出 API.tsv 中 B03 的全部 15 项声明（3 个 Standard Element 类 + 12 个类型）。
三个 Element 均为同步纯计算，输入/预算/回调结果非法时抛出 ``QueryError``（``TypeError`` 子类，
``name == "TypeError"``，message 为 ``DH_STD_QUERY_<后缀>`` 错误码，无自有可枚举字段）。
"""
from __future__ import annotations

from ._bounded import BoundedQueryElement, BoundedQueryLimits, BoundedQueryResult, BoundedQueryTruncationReason
from ._errors import QueryError
from ._graph import GraphPath, GraphQueryElement, GraphQueryLimits, GraphQueryOptions, GraphQueryResult, TypedGraphEdge
from ._vector import VectorCandidate, VectorMatch, VectorQueryElement, VectorQueryOptions, VectorQueryResult

__all__ = [
    "BoundedQueryElement",
    "BoundedQueryLimits",
    "BoundedQueryResult",
    "BoundedQueryTruncationReason",
    "GraphPath",
    "GraphQueryElement",
    "GraphQueryLimits",
    "GraphQueryOptions",
    "GraphQueryResult",
    "TypedGraphEdge",
    "VectorCandidate",
    "VectorMatch",
    "VectorQueryElement",
    "VectorQueryOptions",
    "VectorQueryResult",
]
