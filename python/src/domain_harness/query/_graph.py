"""移植 ``standard-vector-graph.ts`` 的图部分：有向带类型关系图的有限 BFS ``GraphQueryElement``。"""
from __future__ import annotations

from typing import Literal, NotRequired, TypedDict

from ._js import (
    get_prop,
    invalid,
    is_budget,
    is_object_like,
    is_type_instance,
    is_undefined,
    js_truthy,
)

# ``from`` 是 Python 关键字，使用函数式 TypedDict 保持字段名 ``from``/``to``/``type`` 原样。
TypedGraphEdge = TypedDict("TypedGraphEdge", {"from": str, "to": str, "type": str})


class GraphQueryLimits(TypedDict):
    """对应 TS ``GraphQueryLimits``（maxVisited 按实际检查的原始边数计，含方向/类型不匹配边）。"""

    maxDepth: int
    maxVisited: int
    maxReturned: int


class GraphQueryOptions(TypedDict):
    """对应 TS ``GraphQueryOptions``；可选字段 ``target`` / ``relationTypes`` 缺失与 ``UNDEFINED`` 等价，``None`` 非法。"""

    start: str
    target: NotRequired[str]
    direction: Literal["OUT", "IN", "BOTH"]
    relationTypes: NotRequired[list[str]]
    limits: GraphQueryLimits


class GraphPath(TypedDict):
    """对应 TS ``GraphPath``（节点序列与经过的边类型序列）。"""

    nodes: list[str]
    edgeTypes: list[str]


class GraphQueryResult(TypedDict):
    """对应 TS ``GraphQueryResult``；未截断时不携带 ``truncationReason`` 键。"""

    paths: list[GraphPath]
    visited: int
    complete: bool
    truncated: bool
    truncationReason: NotRequired[Literal["VISIT_LIMIT", "RESULT_LIMIT"]]


class GraphQueryElement:
    """有向类型关系图的有限 BFS；每个节点最多产出一条最短发现路径。"""

    def search(self, edges: list[TypedGraphEdge], options: GraphQueryOptions) -> GraphQueryResult:
        if not is_type_instance(edges, list) or not is_object_like(options):
            invalid("GRAPH_INPUT")

        # 一次性快照 options 字段（对应 TS 对象解构，getter 也只读一次）。
        typed_edges: list[object] = edges
        start = get_prop(options, "start")
        target = get_prop(options, "target")
        direction = get_prop(options, "direction")
        limits = get_prop(options, "limits")
        relation_types = get_prop(options, "relationTypes")

        if (
            not is_type_instance(start, str)
            or len(start) == 0
            or (not is_undefined(target) and (not is_type_instance(target, str) or len(target) == 0))
            or (direction != "OUT" and direction != "IN" and direction != "BOTH")
            or not js_truthy(limits)
        ):
            invalid("GRAPH_INPUT")

        max_depth = get_prop(limits, "maxDepth")
        max_visited = get_prop(limits, "maxVisited")
        max_returned = get_prop(limits, "maxReturned")
        if (
            not is_budget(max_depth)
            or not is_budget(max_visited)
            or not is_budget(max_returned)
            or (
                not is_undefined(relation_types)
                and (
                    not is_type_instance(relation_types, list)
                    or any(not is_type_instance(t, str) or len(t) == 0 for t in relation_types)
                )
            )
        ):
            invalid("GRAPH_INPUT")

        has_target = not is_undefined(target)
        types_to_include: set[str] | None = None if is_undefined(relation_types) else set(relation_types)
        paths: list[GraphPath] = []
        visited = 0

        def finish(complete: bool, reason: Literal["VISIT_LIMIT", "RESULT_LIMIT"] | None = None) -> GraphQueryResult:
            if reason is None:
                return {"paths": list(paths), "visited": visited, "complete": complete, "truncated": False}
            return {
                "paths": list(paths), "visited": visited, "complete": complete,
                "truncated": True, "truncationReason": reason,
            }

        # target === start 的零跳特例在所有空源/深度/结果限额提前返回之前处理。
        if has_target and target == start:
            if max_returned == 0:
                return finish(False, "RESULT_LIMIT")
            paths.append({"nodes": [start], "edgeTypes": []})
            return finish(True)
        if len(typed_edges) == 0 or max_depth == 0 or (types_to_include is not None and len(types_to_include) == 0):
            return finish(True)
        if max_returned == 0:
            return finish(False, "RESULT_LIMIT")

        seen: set[str] = {start}
        queue: list[tuple[str, list[str], list[str]]] = [(start, [start], [])]
        index = 0
        while index < len(queue):
            node, path_nodes, path_types = queue[index]
            index += 1
            if len(path_types) >= max_depth:
                continue
            for edge in typed_edges:
                # 先查预算再校验边：预算耗尽时未检查到的坏边不会被读取，直接 VISIT_LIMIT。
                if visited >= max_visited:
                    return finish(False, "VISIT_LIMIT")
                visited += 1
                edge_from = get_prop(edge, "from")
                if not is_type_instance(edge_from, str) or len(edge_from) == 0:
                    invalid("GRAPH_EDGE")
                edge_to = get_prop(edge, "to")
                if not is_type_instance(edge_to, str) or len(edge_to) == 0:
                    invalid("GRAPH_EDGE")
                edge_type = get_prop(edge, "type")
                if not is_type_instance(edge_type, str) or len(edge_type) == 0:
                    invalid("GRAPH_EDGE")

                if types_to_include is not None and edge_type not in types_to_include:
                    continue
                if direction == "OUT":
                    next_node = edge_to if edge_from == node else None
                elif direction == "IN":
                    next_node = edge_from if edge_to == node else None
                elif edge_from == node:
                    next_node = edge_to
                elif edge_to == node:
                    next_node = edge_from
                else:
                    next_node = None
                if next_node is None or next_node in seen:
                    continue
                seen.add(next_node)
                nodes = [*path_nodes, next_node]
                types = [*path_types, edge_type]
                queue.append((next_node, nodes, types))
                # 指定 target 时中间节点仍入队但不产出路径。
                if has_target and next_node != target:
                    continue
                if len(paths) >= max_returned:
                    return finish(False, "RESULT_LIMIT")
                paths.append({"nodes": nodes, "edgeTypes": types})
                if has_target:
                    return finish(True)
        return finish(True)
