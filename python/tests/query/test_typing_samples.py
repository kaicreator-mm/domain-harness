"""B03 typing 样例执行、AST ``assert_type`` 覆盖与负例形状（缺失必填/非法 Literal/参数类型）检查。"""
from __future__ import annotations

import ast
import typing
from pathlib import Path
from typing import get_args, get_origin, get_type_hints

SAMPLE_PATH = Path(__file__).resolve().parent / "query_typing_samples.py"

REQUIRED_TYPE_NAMES = {
    "BoundedQueryLimits", "BoundedQueryResult", "BoundedQueryTruncationReason",
    "GraphPath", "GraphQueryLimits", "GraphQueryOptions", "GraphQueryResult", "TypedGraphEdge",
    "VectorCandidate", "VectorMatch", "VectorQueryOptions", "VectorQueryResult",
    "BoundedQueryElement", "VectorQueryElement", "GraphQueryElement",
}


def test_typing_sample_executes_and_ast_covers_all_15_exports() -> None:
    from . import query_typing_samples

    out = query_typing_samples.check_callable_and_typed_shapes()
    assert out["b_res"]["items"] == [2, 4]
    assert out["trunc"]["truncationReason"] == "RESULT_LIMIT" and out["trunc"]["complete"] is False
    assert [m["id"] for m in out["v_res"]["matches"]] == ["v1"]
    assert out["g_res"]["paths"] == [{"nodes": ["A", "B"], "edgeTypes": ["REL"]}]
    assert out["reason"] == "RESULT_LIMIT"

    source = SAMPLE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(SAMPLE_PATH))
    assert_type_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "assert_type"
    ]
    assert len(assert_type_calls) >= 35
    referenced = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert REQUIRED_TYPE_NAMES <= referenced


def test_typing_negative_shapes_rejected_by_required_keys_and_literals() -> None:
    from domain_harness import query as qmod

    # 必填键不得出现在 __optional_keys__，可选键不得混入 __required_keys__（缺必填键在类型检查期即被拒）
    expected_required = {
        "BoundedQueryLimits": {"maxVisited", "maxReturned"},
        "BoundedQueryResult": {"items", "visited", "complete", "truncated"},
        "VectorCandidate": {"id", "vector", "item"},
        "VectorQueryOptions": {"topK", "maxVisited", "dimension", "metric"},
        "VectorMatch": {"id", "item", "distance"},
        "VectorQueryResult": {"matches", "visited", "complete", "truncated"},
        "TypedGraphEdge": {"from", "to", "type"},
        "GraphQueryLimits": {"maxDepth", "maxVisited", "maxReturned"},
        "GraphQueryOptions": {"start", "direction", "limits"},
        "GraphPath": {"nodes", "edgeTypes"},
        "GraphQueryResult": {"paths", "visited", "complete", "truncated"},
    }
    for name, req in expected_required.items():
        tp = getattr(qmod, name)
        assert typing.is_typeddict(tp)
        assert set(tp.__required_keys__) == req, f"{name} required keys wrong (负例：缺 {req - set(tp.__required_keys__)} 或混入可选键)"
        assert not (set(tp.__required_keys__) & set(tp.__optional_keys__))

    # Literal 取值域拒绝其他字符串（如 direction='BOTH' 合法而 'out'/'INBOUND' 不在 get_args 内）
    assert set(get_args(get_type_hints(qmod.VectorQueryOptions)["metric"])) == {"COSINE", "L2"}
    assert "L1" not in get_args(get_type_hints(qmod.VectorQueryOptions)["metric"])
    assert set(get_args(get_type_hints(qmod.GraphQueryOptions)["direction"])) == {"OUT", "IN", "BOTH"}
    assert "out" not in get_args(get_type_hints(qmod.GraphQueryOptions)["direction"])
    assert set(get_args(qmod.BoundedQueryTruncationReason)) == {"VISIT_LIMIT", "RESULT_LIMIT"}
    assert "LIMIT" not in get_args(qmod.BoundedQueryTruncationReason)

    # 泛型类型参数存在（Generic TypedDict）
    for generic_name in ("BoundedQueryResult", "VectorCandidate", "VectorMatch", "VectorQueryResult"):
        assert len(getattr(qmod, generic_name).__parameters__) == 1
    # 方法参数注解拒绝把 inScope 当参数名（形参名是 in_scope）
    import inspect

    assert "in_scope" in inspect.signature(qmod.VectorQueryElement.search).parameters
    assert "inScope" not in inspect.signature(qmod.VectorQueryElement.search).parameters
